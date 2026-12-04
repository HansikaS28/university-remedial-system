from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.models import RemedialClass, Subject, Teacher, User
from app.schemas.schemas import (
    RemedialClassCreate,
    RemedialClassUpdate,
    RemedialClassResponse,
    ConflictWarning
)
from app.api.deps import get_current_user, get_current_teacher
from app.services.timetable_service import TimetableService, resolve_room_input

router = APIRouter()


def _is_admin_user(user: User) -> bool:
    return bool(user.is_admin or user.role == "ADMIN")


def _ensure_class_owner_or_admin(rem_class: RemedialClass, current_teacher: Teacher) -> None:
    if _is_admin_user(current_teacher.user):
        return
    if rem_class.teacher_id != current_teacher.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to modify another faculty member's remedial schedule."
        )


@router.get("", response_model=List[RemedialClassResponse])
def get_schedules(
    semester: int = Query(5, ge=1, le=8),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(RemedialClass).join(Subject).filter(Subject.semester == semester)

    if current_user.role == "STUDENT":
        if current_user.must_change_password:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Password change required before accessing student portal."
            )
        query = query.filter(RemedialClass.is_published == True)
    elif current_user.role == "TEACHER" and not _is_admin_user(current_user):
        teacher = current_user.teacher_profile
        if not teacher or teacher.approval_status != "APPROVED":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Teacher account is not approved."
            )
        query = query.filter(RemedialClass.teacher_id == teacher.id)

    classes = query.order_by(RemedialClass.session_date.asc(), RemedialClass.start_time.asc()).all()
    return [TimetableService.serialize_class(db, c) for c in classes]


@router.post("/check-conflicts", response_model=ConflictWarning)
def check_conflicts(
    data: RemedialClassCreate,
    exclude_id: Optional[int] = None,
    current_teacher: Teacher = Depends(get_current_teacher),
    db: Session = Depends(get_db)
):
    target_teacher_id = (
        data.teacher_id if (_is_admin_user(current_teacher.user) and data.teacher_id) else current_teacher.id
    )
    target_faculty = (data.faculty_name or "").strip() or current_teacher.name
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
            faculty_name=target_faculty,
            subject_id=data.subject_id,
            teacher_id=target_teacher_id,
            exclude_id=exclude_id,
            strict_validate=True,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("", response_model=RemedialClassResponse)
def create_schedule(
    data: RemedialClassCreate,
    force: bool = False,
    current_teacher: Teacher = Depends(get_current_teacher),
    db: Session = Depends(get_db)
):
    assigned_teacher = current_teacher
    if _is_admin_user(current_teacher.user) and data.teacher_id is not None:
        chosen = db.query(Teacher).filter(
            Teacher.id == data.teacher_id,
            Teacher.approval_status == "APPROVED",
        ).first()
        if not chosen:
            raise HTTPException(status_code=404, detail="Selected approved teacher not found")
        assigned_teacher = chosen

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

    _ensure_class_owner_or_admin(rem_class, current_teacher)

    reassigned_teacher = None
    if data.teacher_id is not None:
        if not _is_admin_user(current_teacher.user) and data.teacher_id != current_teacher.id:
            raise HTTPException(
                status_code=403,
                detail="Only administrators can reassign remedial classes to another faculty member."
            )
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


@router.post("/{class_id}/publish")
def toggle_publish(
    class_id: int,
    current_teacher: Teacher = Depends(get_current_teacher),
    db: Session = Depends(get_db)
):
    rem_class = db.query(RemedialClass).filter(RemedialClass.id == class_id).first()
    if not rem_class:
        raise HTTPException(status_code=404, detail="Remedial class not found")

    _ensure_class_owner_or_admin(rem_class, current_teacher)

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

    _ensure_class_owner_or_admin(rem_class, current_teacher)

    db.delete(rem_class)
    db.commit()
    return {"message": "Remedial schedule deleted successfully"}
