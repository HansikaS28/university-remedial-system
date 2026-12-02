from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.models import User, Teacher
from app.schemas.schemas import TeacherRegistrationResponse
from app.api.deps import get_current_admin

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
