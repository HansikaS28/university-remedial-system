from datetime import datetime
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.models import (
    User,
    Teacher,
    Subject,
    EligibilityCriteria,
    MarksheetUpload,
    MarksheetRecord,
    RemedialClass,
)
from app.schemas.schemas import (
    TeacherRegistrationResponse,
    AdminTeacherSummary,
    ConsolidatedRemedialResponse,
    RemedialClassCreate,
    RemedialClassUpdate,
    RemedialClassResponse,
    ConflictWarning,
)
from app.api.deps import get_current_admin
from app.services.marks_analyzer import MarksAnalyzerService
from app.services.timetable_service import TimetableService, resolve_room_input
from app.services.export_service import ExportService

router = APIRouter()


def _serialize_teacher_registration(teacher: Teacher) -> TeacherRegistrationResponse:
    u = teacher.user
    return TeacherRegistrationResponse(
        id=teacher.id,
        user_id=teacher.user_id,
        name=teacher.name,
        employee_id=teacher.employee_id,
        email=u.email if u else None,
        department=teacher.department,
        approval_status=teacher.approval_status or "APPROVED",
        is_active=bool(u.is_active) if u else False,
        is_admin=bool(u.is_admin or u.role == "ADMIN") if u else False,
        created_at=teacher.created_at,
        reviewed_at=teacher.reviewed_at,
    )


@router.get("/teacher-registrations", response_model=List[TeacherRegistrationResponse])
def list_teacher_registrations(
    status_filter: Optional[str] = Query(None, alias="status"),
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    query = db.query(Teacher).join(User, Teacher.user_id == User.id)
    if status_filter and status_filter.upper() != "ALL":
        query = query.filter(Teacher.approval_status == status_filter.upper().strip())

    teachers = query.order_by(Teacher.id.desc()).all()
    return [_serialize_teacher_registration(t) for t in teachers]


@router.post("/teacher-registrations/{teacher_id}/approve", response_model=TeacherRegistrationResponse)
def approve_teacher_registration(
    teacher_id: int,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    teacher = db.query(Teacher).filter(Teacher.id == teacher_id).first()
    if not teacher or not teacher.user:
        raise HTTPException(status_code=404, detail="Teacher registration not found")

    teacher.approval_status = "APPROVED"
    teacher.reviewed_at = datetime.utcnow()
    teacher.reviewed_by_user_id = current_admin.id
    teacher.user.is_active = True

    db.commit()
    db.refresh(teacher)
    return _serialize_teacher_registration(teacher)


@router.post("/teacher-registrations/{teacher_id}/reject", response_model=TeacherRegistrationResponse)
def reject_teacher_registration(
    teacher_id: int,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    teacher = db.query(Teacher).filter(Teacher.id == teacher_id).first()
    if not teacher or not teacher.user:
        raise HTTPException(status_code=404, detail="Teacher registration not found")

    if teacher.user.is_admin or teacher.user.role == "ADMIN":
        raise HTTPException(status_code=400, detail="Cannot reject an administrator account")

    teacher.approval_status = "REJECTED"
    teacher.reviewed_at = datetime.utcnow()
    teacher.reviewed_by_user_id = current_admin.id
    teacher.user.is_active = False

    db.commit()
    db.refresh(teacher)
    return _serialize_teacher_registration(teacher)


# ---------------------------------------------------------------------------
# 1. ADMIN TEACHER MONITORING (no impersonation / no teacher password needed)
# ---------------------------------------------------------------------------

def _get_teacher_monitoring_scope(teacher: Teacher) -> bool:
    """Allow legacy bootstrap admin fallback only for the bootstrap admin teacher."""
    return bool(teacher.user and (teacher.user.is_admin or teacher.user.role == "ADMIN"))


@router.get("/teachers", response_model=List[AdminTeacherSummary])
def list_approved_teachers(
    semester: int = Query(5, ge=1, le=8),
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    teachers = (
        db.query(Teacher)
        .join(User, Teacher.user_id == User.id)
        .filter(Teacher.approval_status == "APPROVED")
        .order_by(Teacher.name.asc())
        .all()
    )

    summaries: List[AdminTeacherSummary] = []
    for t in teachers:
        allow_fallback = _get_teacher_monitoring_scope(t)
        stats = MarksAnalyzerService.get_dashboard_stats(
            db,
            semester=semester,
            teacher_id=t.id,
            allow_global_fallback=allow_fallback,
        )
        uploads_count = db.query(MarksheetUpload).filter(
            MarksheetUpload.uploaded_by_teacher_id == t.id
        ).count()
        assigned_codes = sorted({
            *[item["subject_code"] for item in stats.subject_breakdown],
            *[c["subject_code"] for c in stats.assigned_classes],
            *[s.code for s in db.query(Subject).filter(Subject.teacher_id == t.id, Subject.semester == semester).all()],
        })

        summaries.append(AdminTeacherSummary(
            id=t.id,
            user_id=t.user_id,
            name=t.name,
            employee_id=t.employee_id,
            email=t.user.email if t.user else None,
            department=t.department,
            approval_status=t.approval_status or "APPROVED",
            is_admin=bool(t.user and (t.user.is_admin or t.user.role == "ADMIN")),
            subjects_count=len(assigned_codes),
            total_students=stats.total_students,
            remedial_students=stats.remedial_students,
            uploaded_marksheets_count=uploads_count if not allow_fallback else max(uploads_count, len(stats.recent_uploads)),
            timetables_count=len(stats.assigned_classes),
            assigned_subjects=assigned_codes,
        ))

    return summaries


@router.get("/teachers/{teacher_id}/dashboard")
def get_teacher_monitoring_dashboard(
    teacher_id: int,
    semester: int = Query(5, ge=1, le=8),
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    teacher = db.query(Teacher).filter(Teacher.id == teacher_id).first()
    if not teacher or not teacher.user:
        raise HTTPException(status_code=404, detail="Teacher not found")

    allow_fallback = _get_teacher_monitoring_scope(teacher)

    stats = MarksAnalyzerService.get_dashboard_stats(
        db,
        semester=semester,
        teacher_id=teacher.id,
        allow_global_fallback=allow_fallback,
    )
    students = MarksAnalyzerService.get_teacher_students(
        db,
        semester=semester,
        teacher_id=teacher.id,
        allow_global_fallback=allow_fallback,
    )
    remedial_lists = MarksAnalyzerService.get_subject_remedial_lists(
        db,
        semester=semester,
        teacher_id=teacher.id,
        allow_global_fallback=allow_fallback,
    )

    # Assigned subjects across direct assignment, uploaded marksheets, and scheduled classes
    subject_ids = {
        s.id for s in db.query(Subject.id).filter(Subject.teacher_id == teacher.id, Subject.semester == semester).all()
    }
    subject_ids |= {
        r[0] for r in db.query(MarksheetRecord.subject_id)
        .join(MarksheetUpload, MarksheetRecord.marksheet_id == MarksheetUpload.id)
        .filter(MarksheetUpload.uploaded_by_teacher_id == teacher.id)
        .distinct()
        .all()
    }
    subject_ids |= {
        c["subject_id"] for c in stats.assigned_classes
    }

    if subject_ids:
        assigned_subject_rows = db.query(Subject).filter(
            Subject.id.in_(subject_ids), Subject.semester == semester
        ).all()
    elif allow_fallback:
        assigned_subject_rows = db.query(Subject).filter(Subject.semester == semester).all()
    else:
        assigned_subject_rows = []

    assigned_subjects = []
    for s in assigned_subject_rows:
        crit = db.query(EligibilityCriteria).filter(
            EligibilityCriteria.subject_id == s.id,
            EligibilityCriteria.semester == semester,
        ).first()
        assigned_subjects.append({
            "id": s.id,
            "code": s.code,
            "name": s.name,
            "department": s.department,
            "semester": s.semester,
            "min_marks": crit.min_marks if crit else 20.0,
            "max_marks": crit.max_marks if crit else 100.0,
        })

    # Uploaded marksheets owned by this teacher
    uploads_q = db.query(MarksheetUpload).filter(
        MarksheetUpload.uploaded_by_teacher_id == teacher.id
    )
    uploads_list = uploads_q.order_by(MarksheetUpload.upload_date.desc(), MarksheetUpload.id.desc()).all()
    if not uploads_list and allow_fallback:
        uploads_list = db.query(MarksheetUpload).order_by(
            MarksheetUpload.upload_date.desc(), MarksheetUpload.id.desc()
        ).all()

    uploaded_marksheets = [
        {
            "id": u.id,
            "filename": u.filename,
            "file_type": u.file_type,
            "upload_date": u.upload_date.strftime("%Y-%m-%d %H:%M"),
            "total_records": u.total_records,
            "status": u.status,
        }
        for u in uploads_list
    ]

    classes_q = db.query(RemedialClass).join(Subject).filter(Subject.semester == semester)
    if allow_fallback:
        classes_q = classes_q.filter(
            (RemedialClass.teacher_id == teacher.id) | (RemedialClass.teacher_id.is_(None))
        )
    else:
        classes_q = classes_q.filter(RemedialClass.teacher_id == teacher.id)
    timetables = [
        TimetableService.serialize_class(db, c)
        for c in classes_q.order_by(RemedialClass.session_date.asc(), RemedialClass.start_time.asc()).all()
    ]

    return {
        "teacher": {
            "id": teacher.id,
            "user_id": teacher.user_id,
            "name": teacher.name,
            "employee_id": teacher.employee_id,
            "email": teacher.user.email,
            "department": teacher.department,
            "approval_status": teacher.approval_status,
            "is_admin": bool(teacher.user.is_admin or teacher.user.role == "ADMIN"),
        },
        "assigned_subjects": assigned_subjects,
        "stats": stats,
        "students": students,
        "remedial_lists": remedial_lists,
        "uploaded_marksheets": uploaded_marksheets,
        "timetables": timetables,
    }


# ---------------------------------------------------------------------------
# 2. CONSOLIDATED UNIVERSITY REMEDIAL LIST & EXCEL EXPORT
# ---------------------------------------------------------------------------

@router.get("/remedial-list", response_model=ConsolidatedRemedialResponse)
def get_consolidated_remedial_list(
    semester: Optional[int] = Query(5, ge=1, le=8),
    search: Optional[str] = None,
    faculty: Optional[str] = None,
    subject: Optional[str] = None,
    student: Optional[str] = None,
    date: Optional[str] = None,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return MarksAnalyzerService.get_consolidated_university_remedial_list(
        db,
        semester=semester,
        search=search,
        faculty=faculty,
        subject=subject,
        student=student,
        date=date,
    )


@router.get("/remedial-list/export/excel")
def export_consolidated_remedial_excel(
    semester: Optional[int] = Query(5, ge=1, le=8),
    search: Optional[str] = None,
    faculty: Optional[str] = None,
    subject: Optional[str] = None,
    student: Optional[str] = None,
    date: Optional[str] = None,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    buffer = ExportService.export_consolidated_excel(
        db,
        semester=semester,
        search=search,
        faculty=faculty,
        subject=subject,
        student=student,
        date=date,
    )
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=University_Consolidated_Remedial_List.xlsx"},
    )


# ---------------------------------------------------------------------------
# 3. CENTRALIZED ADMIN TIMETABLE MANAGEMENT & CONFLICT DETECTION
# ---------------------------------------------------------------------------

@router.get("/subjects")
def list_all_subjects(
    semester: Optional[int] = Query(5, ge=1, le=8),
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = db.query(Subject)
    if semester is not None:
        q = q.filter(Subject.semester == semester)
    subjects = q.order_by(Subject.code.asc()).all()
    return [
        {
            "id": s.id,
            "code": s.code,
            "name": s.name,
            "department": s.department,
            "semester": s.semester,
            "teacher_id": s.teacher_id,
            "assigned_teacher_name": s.assigned_teacher.name if s.assigned_teacher else None,
        }
        for s in subjects
    ]


@router.get("/timetable", response_model=List[RemedialClassResponse])
def list_university_timetable(
    semester: Optional[int] = Query(5, ge=1, le=8),
    teacher_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    date: Optional[str] = None,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = db.query(RemedialClass).join(Subject)
    if semester is not None:
        q = q.filter(Subject.semester == semester)
    if teacher_id is not None:
        q = q.filter(RemedialClass.teacher_id == teacher_id)
    if subject_id is not None:
        q = q.filter(RemedialClass.subject_id == subject_id)
    if date:
        q = q.filter(RemedialClass.session_date == date.strip())

    classes = q.order_by(RemedialClass.session_date.asc(), RemedialClass.start_time.asc()).all()
    return [TimetableService.serialize_class(db, c) for c in classes]


@router.post("/timetable/check-conflicts", response_model=ConflictWarning)
def check_admin_timetable_conflicts(
    data: RemedialClassCreate,
    exclude_id: Optional[int] = None,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    resolved_faculty = (data.faculty_name or "").strip()
    if data.teacher_id is not None:
        teacher = db.query(Teacher).filter(
            Teacher.id == data.teacher_id,
            Teacher.approval_status == "APPROVED",
        ).first()
        if not teacher:
            raise HTTPException(status_code=404, detail="Selected approved teacher not found")
        resolved_faculty = resolved_faculty or teacher.name

    try:
        resolved_room = resolve_room_input(
            classroom=data.classroom,
            room_number=data.room_number,
            required=False,
        )
        return TimetableService.check_conflicts(
            db=db,
            session_date=data.session_date,
            start_time_str=data.start_time,
            end_time_str=data.end_time,
            classroom=resolved_room,
            faculty_name=resolved_faculty,
            subject_id=data.subject_id,
            teacher_id=data.teacher_id,
            exclude_id=exclude_id,
            strict_validate=True,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/timetable", response_model=RemedialClassResponse)
def create_admin_timetable_class(
    data: RemedialClassCreate,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    assigned_teacher: Optional[Teacher] = None
    if data.teacher_id is not None:
        assigned_teacher = db.query(Teacher).filter(
            Teacher.id == data.teacher_id,
            Teacher.approval_status == "APPROVED",
        ).first()
        if not assigned_teacher:
            raise HTTPException(status_code=404, detail="Selected approved teacher not found")

    try:
        return TimetableService.create_class_schedule(
            db=db,
            data=data,
            assigned_teacher=assigned_teacher,
            allow_conflict_override=False,
        )
    except LookupError as e:
        db.rollback()
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(e))


@router.put("/timetable/{class_id}", response_model=RemedialClassResponse)
def update_admin_timetable_class(
    class_id: int,
    data: RemedialClassUpdate,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    rem_class = db.query(RemedialClass).filter(RemedialClass.id == class_id).first()
    if not rem_class:
        raise HTTPException(status_code=404, detail="Remedial class not found")

    reassigned_teacher: Optional[Teacher] = None
    if data.teacher_id is not None:
        reassigned_teacher = db.query(Teacher).filter(
            Teacher.id == data.teacher_id,
            Teacher.approval_status == "APPROVED",
        ).first()
        if not reassigned_teacher:
            raise HTTPException(status_code=404, detail="Selected approved teacher not found")

    try:
        return TimetableService.update_class_schedule(
            db=db,
            rem_class=rem_class,
            data=data,
            reassigned_teacher=reassigned_teacher,
            allow_conflict_override=False,
        )
    except LookupError as e:
        db.rollback()
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/timetable/{class_id}/publish")
def toggle_admin_timetable_publish(
    class_id: int,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    rem_class = db.query(RemedialClass).filter(RemedialClass.id == class_id).first()
    if not rem_class:
        raise HTTPException(status_code=404, detail="Remedial class not found")

    rem_class.is_published = not rem_class.is_published
    db.commit()
    return {
        "id": rem_class.id,
        "is_published": rem_class.is_published,
        "message": f"Schedule {'published' if rem_class.is_published else 'unpublished'} successfully"
    }


@router.delete("/timetable/{class_id}")
def delete_admin_timetable_class(
    class_id: int,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    rem_class = db.query(RemedialClass).filter(RemedialClass.id == class_id).first()
    if not rem_class:
        raise HTTPException(status_code=404, detail="Remedial class not found")

    db.delete(rem_class)
    db.commit()
    return {"message": "Remedial schedule deleted successfully"}
