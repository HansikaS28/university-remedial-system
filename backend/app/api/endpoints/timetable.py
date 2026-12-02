from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.models import RemedialClass, Subject, Teacher, User, Student, RemedialEnrollment
from app.schemas.schemas import (
    RemedialClassCreate,
    RemedialClassUpdate,
    RemedialClassResponse,
    ConflictWarning
)
from app.api.deps import get_current_user, get_current_teacher
from app.services.timetable_service import TimetableService

router = APIRouter()

@router.get("", response_model=List[RemedialClassResponse])
def get_schedules(
    semester: int = Query(5, ge=1, le=8),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(RemedialClass).join(Subject).filter(Subject.semester == semester)

    # If student, require password change completion first and show ONLY published classes
    if current_user.role == "STUDENT":
        if current_user.must_change_password:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Password change required before accessing student portal."
            )
        query = query.filter(RemedialClass.is_published == True)

    classes = query.order_by(RemedialClass.session_date.asc(), RemedialClass.start_time.asc()).all()

    results = []
    for c in classes:
        enrolled_count = db.query(RemedialEnrollment).filter(
            RemedialEnrollment.remedial_class_id == c.id
        ).count()

        results.append(RemedialClassResponse(
            id=c.id,
            subject_id=c.subject_id,
            subject_code=c.subject.code,
            subject_name=c.subject.name,
            faculty_name=c.faculty_name,
            session_date=c.session_date,
            start_time=c.start_time,
            end_time=c.end_time,
            classroom=c.classroom,
            additional_instructions=c.additional_instructions,
            is_published=c.is_published,
            enrolled_student_count=enrolled_count,
            created_at=c.created_at
        ))
    return results

@router.post("/check-conflicts", response_model=ConflictWarning)
def check_conflicts(
    data: RemedialClassCreate,
    exclude_id: Optional[int] = None,
    current_teacher: Teacher = Depends(get_current_teacher),
    db: Session = Depends(get_db)
):
    return TimetableService.check_conflicts(
        db=db,
        session_date=data.session_date,
        start_time_str=data.start_time,
        end_time_str=data.end_time,
        classroom=data.classroom,
        faculty_name=data.faculty_name,
        exclude_id=exclude_id
    )

@router.post("", response_model=RemedialClassResponse)
def create_schedule(
    data: RemedialClassCreate,
    force: bool = False,
    current_teacher: Teacher = Depends(get_current_teacher),
    db: Session = Depends(get_db)
):
    # Check subject
    subject = db.query(Subject).filter(Subject.id == data.subject_id).first()
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found")

    # Conflict check
    conflict = TimetableService.check_conflicts(
        db=db,
        session_date=data.session_date,
        start_time_str=data.start_time,
        end_time_str=data.end_time,
        classroom=data.classroom,
        faculty_name=data.faculty_name
    )

    if conflict.has_conflict and not force:
        raise HTTPException(
            status_code=409,
            detail=f"{conflict.conflict_type}: {conflict.message}"
        )

    rem_class = RemedialClass(
        subject_id=data.subject_id,
        teacher_id=current_teacher.id,
        faculty_name=data.faculty_name,
        session_date=data.session_date,
        start_time=data.start_time,
        end_time=data.end_time,
        classroom=data.classroom,
        additional_instructions=data.additional_instructions,
        is_published=data.is_published
    )
    db.add(rem_class)
    db.commit()
    db.refresh(rem_class)

    # Automatically enroll remedial students
    TimetableService.sync_remedial_enrollments(db, rem_class)

    enrolled_count = db.query(RemedialEnrollment).filter(
        RemedialEnrollment.remedial_class_id == rem_class.id
    ).count()

    return RemedialClassResponse(
        id=rem_class.id,
        subject_id=rem_class.subject_id,
        subject_code=subject.code,
        subject_name=subject.name,
        faculty_name=rem_class.faculty_name,
        session_date=rem_class.session_date,
        start_time=rem_class.start_time,
        end_time=rem_class.end_time,
        classroom=rem_class.classroom,
        additional_instructions=rem_class.additional_instructions,
        is_published=rem_class.is_published,
        enrolled_student_count=enrolled_count,
        created_at=rem_class.created_at
    )

@router.put("/{class_id}", response_model=RemedialClassResponse)
def update_schedule(
    class_id: int,
    data: RemedialClassUpdate,
    force: bool = False,
    current_teacher: Teacher = Depends(get_current_teacher),
    db: Session = Depends(get_db)
):
    rem_class = db.query(RemedialClass).filter(RemedialClass.id == class_id).first()
    if not rem_class:
        raise HTTPException(status_code=404, detail="Remedial class not found")

    target_date = data.session_date or rem_class.session_date
    target_start = data.start_time or rem_class.start_time
    target_end = data.end_time or rem_class.end_time
    target_room = data.classroom or rem_class.classroom
    target_faculty = data.faculty_name or rem_class.faculty_name

    conflict = TimetableService.check_conflicts(
        db=db,
        session_date=target_date,
        start_time_str=target_start,
        end_time_str=target_end,
        classroom=target_room,
        faculty_name=target_faculty,
        exclude_id=rem_class.id
    )

    if conflict.has_conflict and not force:
        raise HTTPException(
            status_code=409,
            detail=f"{conflict.conflict_type}: {conflict.message}"
        )

    for field, val in data.model_dump(exclude_unset=True).items():
        setattr(rem_class, field, val)

    db.commit()
    db.refresh(rem_class)

    # Re-sync enrollments
    TimetableService.sync_remedial_enrollments(db, rem_class)

    enrolled_count = db.query(RemedialEnrollment).filter(
        RemedialEnrollment.remedial_class_id == rem_class.id
    ).count()

    return RemedialClassResponse(
        id=rem_class.id,
        subject_id=rem_class.subject_id,
        subject_code=rem_class.subject.code,
        subject_name=rem_class.subject.name,
        faculty_name=rem_class.faculty_name,
        session_date=rem_class.session_date,
        start_time=rem_class.start_time,
        end_time=rem_class.end_time,
        classroom=rem_class.classroom,
        additional_instructions=rem_class.additional_instructions,
        is_published=rem_class.is_published,
        enrolled_student_count=enrolled_count,
        created_at=rem_class.created_at
    )

@router.post("/{class_id}/publish")
def toggle_publish(
    class_id: int,
    current_teacher: Teacher = Depends(get_current_teacher),
    db: Session = Depends(get_db)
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

@router.delete("/{class_id}")
def delete_schedule(
    class_id: int,
    current_teacher: Teacher = Depends(get_current_teacher),
    db: Session = Depends(get_db)
):
    rem_class = db.query(RemedialClass).filter(RemedialClass.id == class_id).first()
    if not rem_class:
        raise HTTPException(status_code=404, detail="Remedial class not found")

    db.delete(rem_class)
    db.commit()
    return {"message": "Remedial schedule deleted successfully"}
