from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import verify_password, create_access_token
from app.models.models import User, Teacher, Student
from app.schemas.schemas import LoginRequest, Token, UserResponse
from app.api.deps import get_current_user

router = APIRouter()

@router.post("/login", response_model=Token)
def login(login_req: LoginRequest, db: Session = Depends(get_db)):
    login_id = login_req.username.strip()
    user = db.query(User).filter(
        (User.username == login_id) | 
        (User.username == login_id.upper()) |
        (User.email == login_id.lower())
    ).first()

    if not user or not verify_password(login_req.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username/USN or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Determine user's full name
    name = user.username
    if user.role == "TEACHER" and user.teacher_profile:
        name = user.teacher_profile.name
    elif user.role == "STUDENT" and user.student_profile:
        name = user.student_profile.name

    access_token = create_access_token(
        subject=user.username,
        role=user.role
    )

    return Token(
        access_token=access_token,
        token_type="bearer",
        role=user.role,
        username=user.username,
        name=name
    )

@router.get("/me")
def get_current_user_info(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile_data = {
        "id": current_user.id,
        "username": current_user.username,
        "email": current_user.email,
        "role": current_user.role,
    }
    if current_user.role == "TEACHER" and current_user.teacher_profile:
        profile_data["name"] = current_user.teacher_profile.name
        profile_data["department"] = current_user.teacher_profile.department
        profile_data["employee_id"] = current_user.teacher_profile.employee_id
    elif current_user.role == "STUDENT" and current_user.student_profile:
        profile_data["name"] = current_user.student_profile.name
        profile_data["usn"] = current_user.student_profile.usn
        profile_data["department"] = current_user.student_profile.department
        profile_data["semester"] = current_user.student_profile.semester

    return profile_data
