import os
import shutil
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.config import settings
from app.core.security import get_password_hash, generate_temporary_password
from app.models.models import (
    User, Teacher, Student, Subject, StudentMark, EligibilityCriteria,
    MarksheetUpload, MarksheetRecord, RemedialClass, RemedialEnrollment
)
from app.schemas.schemas import (
    TeacherDashboardStats,
    MarksheetPreviewResponse,
    ConfirmMarksheetRequest,
    SubjectRemedialList,
    EligibilityCriteriaResponse,
    EligibilityCriteriaUpdate,
    SubjectResponse,
    ResetStudentPasswordResponse
)
from app.api.deps import get_current_teacher
from app.services.file_parser import FileParserService
from app.services.marks_analyzer import MarksAnalyzerService
from app.services.export_service import ExportService
from app.services.timetable_service import TimetableService

router = APIRouter()


def _is_admin_teacher(teacher: Teacher) -> bool:
    return bool(teacher.user and (teacher.user.is_admin or teacher.user.role == "ADMIN"))


def _get_teacher_authorized_subject_ids(db: Session, teacher: Teacher, semester: Optional[int] = None) -> set:
    sub_ids = {
        s.id for s in db.query(Subject.id).filter(Subject.teacher_id == teacher.id).all()
    }
    rec_ids = {
        r[0] for r in db.query(MarksheetRecord.subject_id)
        .join(MarksheetUpload, MarksheetRecord.marksheet_id == MarksheetUpload.id)
        .filter(MarksheetUpload.uploaded_by_teacher_id == teacher.id)
        .distinct()
        .all()
    }
    cls_ids = {
        c.subject_id for c in db.query(RemedialClass).filter(RemedialClass.teacher_id == teacher.id).all()
    }
    all_ids = sub_ids | rec_ids | cls_ids
    if semester is not None and all_ids:
        all_ids = {
            s.id for s in db.query(Subject.id).filter(Subject.id.in_(all_ids), Subject.semester == semester).all()
        }
    return all_ids


@router.get("/dashboard", response_model=TeacherDashboardStats)
def get_dashboard(
    semester: int = Query(5, ge=1, le=8),
    upload_id: Optional[int] = None,
    current_teacher: Teacher = Depends(get_current_teacher),
    db: Session = Depends(get_db)
):
    return MarksAnalyzerService.get_dashboard_stats(
        db,
        semester=semester,
        upload_id=upload_id,
        teacher_id=current_teacher.id,
        allow_global_fallback=_is_admin_teacher(current_teacher),
    )

@router.post("/upload-marksheet", response_model=MarksheetPreviewResponse)
async def upload_marksheet(
    file: UploadFile = File(...),
    current_teacher: Teacher = Depends(get_current_teacher)
):
    filename = file.filename or "marksheet"
    ext = os.path.splitext(filename)[1].lower()
    allowed_exts = {".xlsx", ".xls", ".csv", ".docx", ".pdf"}
    if ext not in allowed_exts:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type '{ext}'. Supported formats: Excel (.xlsx, .xls), CSV (.csv), Word (.docx), PDF (.pdf)"
        )

    # Save to temp location
    temp_path = os.path.join(settings.UPLOAD_DIR, f"temp_{filename}")
    try:
        with open(temp_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        # Parse
        preview = FileParserService.parse_file(temp_path, filename)
        return preview
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"File parsing error: {str(e)}")
    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass

@router.post("/confirm-marksheet")
def confirm_marksheet(
    req: ConfirmMarksheetRequest,
    current_teacher: Teacher = Depends(get_current_teacher),
    db: Session = Depends(get_db)
):
    if not req.records:
        raise HTTPException(status_code=400, detail="Cannot save empty marksheet records.")

    # Evaluate, store marks, and sync timetable enrollments atomically
    try:
        upload_record = MarksheetUpload(
            filename=req.filename,
            file_type=req.file_type,
            uploaded_by_teacher_id=current_teacher.id,
            total_records=len(req.records),
            status="COMPLETED"
        )
        db.add(upload_record)
        db.flush()

        records_dict = [r.model_dump() for r in req.records]

        result = MarksAnalyzerService.evaluate_and_save_marks(
            db=db,
            records=records_dict,
            criteria_map=req.criteria,
            marksheet_id=upload_record.id,
            max_marks_map=req.max_marks_map,
            default_max_marks=req.default_max_marks,
            auto_commit=False,
            teacher_id=current_teacher.id
        )

        TimetableService.sync_enrollments_for_upload(
            db=db,
            upload_id=upload_record.id,
            auto_commit=False
        )

        db.commit()
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Marksheet processed and students segregated successfully",
        "upload_id": upload_record.id,
        "processed_students": result["processed_students"],
        "total_evaluations": result["total_evaluations"],
        "provisioned_accounts_count": len(result.get("provisioned_accounts", [])),
        "provisioned_accounts": result.get("provisioned_accounts", []),
    }

@router.get("/students")
def list_students(
    search: Optional[str] = None,
    subject: Optional[str] = None,
    status: Optional[str] = None,
    semester: int = Query(5, ge=1, le=8),
    upload_id: Optional[int] = None,
    current_teacher: Teacher = Depends(get_current_teacher),
    db: Session = Depends(get_db)
):
    return MarksAnalyzerService.get_teacher_students(
        db=db,
        semester=semester,
        search=search,
        subject=subject,
        status=status,
        upload_id=upload_id,
        teacher_id=current_teacher.id,
        allow_global_fallback=_is_admin_teacher(current_teacher),
    )

@router.post("/students/{student_id}/reset-password", response_model=ResetStudentPasswordResponse)
def reset_student_password(
    student_id: int,
    current_teacher: Teacher = Depends(get_current_teacher),
    db: Session = Depends(get_db)
):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    if not _is_admin_teacher(current_teacher):
        in_teacher_upload = (
            db.query(MarksheetRecord.id)
            .join(MarksheetUpload, MarksheetRecord.marksheet_id == MarksheetUpload.id)
            .filter(
                MarksheetRecord.student_id == student.id,
                MarksheetUpload.uploaded_by_teacher_id == current_teacher.id,
            )
            .first()
            is not None
        )
        in_teacher_class = (
            db.query(RemedialEnrollment.id)
            .join(RemedialClass, RemedialEnrollment.remedial_class_id == RemedialClass.id)
            .filter(
                RemedialEnrollment.student_id == student.id,
                RemedialClass.teacher_id == current_teacher.id,
            )
            .first()
            is not None
        )
        if not (in_teacher_upload or in_teacher_class):
            raise HTTPException(
                status_code=403,
                detail="You are not authorized to reset credentials for a student outside your classes."
            )

    temp_password = generate_temporary_password()
    hashed_pwd = get_password_hash(temp_password)

    user = student.user
    if user:
        if user.role != "STUDENT":
            raise HTTPException(status_code=400, detail="Cannot reset password for a non-student account")
        user.hashed_password = hashed_pwd
        user.must_change_password = True
        user.is_active = True
    else:
        existing_user = db.query(User).filter(func.upper(User.username) == student.usn.upper()).first()
        if existing_user:
            if existing_user.role != "STUDENT":
                raise HTTPException(status_code=400, detail="Username conflict with non-student account")
            user = existing_user
            user.hashed_password = hashed_pwd
            user.must_change_password = True
            user.is_active = True
        else:
            candidate_email = f"{student.usn.lower()}@university.edu"
            email_taken = db.query(User.id).filter(func.lower(User.email) == candidate_email).first() is not None
            user = User(
                username=student.usn,
                email=None if email_taken else candidate_email,
                hashed_password=hashed_pwd,
                role="STUDENT",
                is_active=True,
                must_change_password=True
            )
            db.add(user)
            db.flush()
        student.user_id = user.id

    db.commit()

    return ResetStudentPasswordResponse(
        student_id=student.id,
        usn=student.usn,
        name=student.name,
        username=user.username,
        temporary_password=temp_password,
        must_change_password=True,
        message="Temporary password generated. This password is shown only once and must be changed on next login."
    )

@router.get("/remedial-lists", response_model=List[SubjectRemedialList])
def get_remedial_lists(
    semester: int = Query(5, ge=1, le=8),
    upload_id: Optional[int] = None,
    current_teacher: Teacher = Depends(get_current_teacher),
    db: Session = Depends(get_db)
):
    return MarksAnalyzerService.get_subject_remedial_lists(
        db,
        semester=semester,
        upload_id=upload_id,
        teacher_id=current_teacher.id,
        allow_global_fallback=_is_admin_teacher(current_teacher),
    )

@router.get("/criteria", response_model=List[EligibilityCriteriaResponse])
def get_criteria(
    semester: int = Query(5, ge=1, le=8),
    current_teacher: Teacher = Depends(get_current_teacher),
    db: Session = Depends(get_db)
):
    subjects_q = db.query(Subject).filter(Subject.semester == semester)
    if not _is_admin_teacher(current_teacher):
        auth_ids = _get_teacher_authorized_subject_ids(db, current_teacher, semester=semester)
        subjects = subjects_q.filter(Subject.id.in_(auth_ids)).all() if auth_ids else []
    else:
        subjects = subjects_q.all()
    responses = []
    for sub in subjects:
        crit = db.query(EligibilityCriteria).filter(
            EligibilityCriteria.subject_id == sub.id,
            EligibilityCriteria.semester == semester
        ).first()
        min_m = crit.min_marks if crit else 20.0
        max_m = crit.max_marks if crit else 100.0
        crit_id = crit.id if crit else 0

        responses.append(EligibilityCriteriaResponse(
            id=crit_id,
            subject_id=sub.id,
            subject_code=sub.code,
            subject_name=sub.name,
            semester=semester,
            min_marks=min_m,
            max_marks=max_m
        ))
    return responses

@router.put("/criteria")
def update_criteria(
    criteria_updates: List[EligibilityCriteriaUpdate],
    current_teacher: Teacher = Depends(get_current_teacher),
    db: Session = Depends(get_db)
):
    is_admin = _is_admin_teacher(current_teacher)
    auth_subject_ids = None if is_admin else _get_teacher_authorized_subject_ids(db, current_teacher)
    active_upload = MarksAnalyzerService.get_latest_completed_upload(
        db, teacher_id=current_teacher.id, allow_global_fallback=is_admin
    )
    for u in criteria_updates:
        if not is_admin and u.subject_id not in auth_subject_ids:
            raise HTTPException(
                status_code=403,
                detail="You are not authorized to modify criteria for another teacher's subject."
            )
        if u.max_marks <= 0:
            raise HTTPException(status_code=400, detail="Maximum marks must be greater than 0.")
        if u.min_marks < 0 or u.min_marks > u.max_marks:
            raise HTTPException(
                status_code=400,
                detail=f"Minimum passing marks ({u.min_marks}) cannot exceed maximum marks ({u.max_marks})."
            )

        crit = db.query(EligibilityCriteria).filter(
            EligibilityCriteria.subject_id == u.subject_id,
            EligibilityCriteria.semester == u.semester
        ).first()

        if not crit:
            crit = EligibilityCriteria(
                subject_id=u.subject_id,
                semester=u.semester,
                min_marks=u.min_marks,
                max_marks=u.max_marks
            )
            db.add(crit)
        else:
            crit.min_marks = u.min_marks
            crit.max_marks = u.max_marks

        # Re-evaluate all existing student marks for this subject using actual max marks
        marks = db.query(StudentMark).filter(StudentMark.subject_id == u.subject_id).all()
        for m in marks:
            m.status = MarksAnalyzerService.calculate_status(
                m.marks_obtained, u.min_marks, m.max_marks, u.max_marks
            )

        # Re-evaluate ONLY the latest confirmed upload's MarksheetRecord rows; preserve historical uploads
        if active_upload is not None:
            latest_recs = db.query(MarksheetRecord).filter(
                MarksheetRecord.marksheet_id == active_upload.id,
                MarksheetRecord.subject_id == u.subject_id
            ).all()
            for r in latest_recs:
                eff_min = MarksAnalyzerService.get_effective_min_criteria(
                    u.min_marks, r.max_marks, u.max_marks
                )
                r.min_criteria = eff_min
                r.status = MarksAnalyzerService.calculate_status(r.marks_obtained, eff_min)

    if active_upload is not None:
        db.flush()
        TimetableService.sync_enrollments_for_upload(db, active_upload.id, auto_commit=False)

    db.commit()
    return {"message": "Criteria updated and marks re-evaluated successfully"}

@router.get("/subjects", response_model=List[SubjectResponse])
def get_subjects(
    semester: int = Query(5, ge=1, le=8),
    current_teacher: Teacher = Depends(get_current_teacher),
    db: Session = Depends(get_db)
):
    subjects_q = db.query(Subject).filter(Subject.semester == semester)
    if not _is_admin_teacher(current_teacher):
        auth_ids = _get_teacher_authorized_subject_ids(db, current_teacher, semester=semester)
        subjects = subjects_q.filter(Subject.id.in_(auth_ids)).all() if auth_ids else []
    else:
        subjects = subjects_q.all()
    res = []
    for s in subjects:
        crit = db.query(EligibilityCriteria).filter(
            EligibilityCriteria.subject_id == s.id,
            EligibilityCriteria.semester == semester
        ).first()
        res.append(SubjectResponse(
            id=s.id,
            code=s.code,
            name=s.name,
            department=s.department,
            semester=s.semester,
            min_marks=crit.min_marks if crit else 20.0,
            max_marks=crit.max_marks if crit else 100.0
        ))
    return res

@router.get("/export/excel")
def export_excel_remedials(
    semester: int = Query(5, ge=1, le=8),
    subject: Optional[str] = None,
    current_teacher: Teacher = Depends(get_current_teacher),
    db: Session = Depends(get_db)
):
    buffer = ExportService.export_excel(
        db,
        semester=semester,
        subject_code=subject,
        teacher_id=current_teacher.id,
        allow_global_fallback=_is_admin_teacher(current_teacher),
    )
    filename = f"Remedial_Students_List_Sem_{semester}.xlsx"
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@router.get("/export/pdf")
def export_pdf_remedials(
    semester: int = Query(5, ge=1, le=8),
    subject: Optional[str] = None,
    current_teacher: Teacher = Depends(get_current_teacher),
    db: Session = Depends(get_db)
):
    buffer = ExportService.export_pdf(
        db,
        semester=semester,
        subject_code=subject,
        teacher_id=current_teacher.id,
        allow_global_fallback=_is_admin_teacher(current_teacher),
    )
    filename = f"Remedial_Students_List_Sem_{semester}.pdf"
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )
