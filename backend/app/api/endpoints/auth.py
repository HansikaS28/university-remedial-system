from datetime import datetime, timedelta
from email.message import EmailMessage
import re
import secrets
import smtplib
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    verify_password,
    get_password_hash,
    create_access_token,
    validate_password_strength,
    hash_reset_token,
)
from app.models.models import User, Teacher, Student, PasswordResetToken
from app.schemas.schemas import (
    LoginRequest,
    Token,
    ChangePasswordRequest,
    StudentRegisterRequest,
    TeacherRegisterRequest,
    ForgotPasswordRequest,
    ResetPasswordConfirmRequest,
)
from app.api.deps import get_current_user

router = APIRouter()

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _is_valid_email(value: str) -> bool:
    return bool(EMAIL_REGEX.match(value.strip()))


def _normalize_name(value: str) -> str:
    return " ".join(value.strip().split()).lower()


def _find_user_by_identifier(db: Session, identifier: str) -> Optional[User]:
    login_id = identifier.strip()
    if not login_id:
        return None
    user = db.query(User).filter(
        (User.username == login_id) |
        (func.upper(User.username) == login_id.upper()) |
        (func.lower(User.email) == login_id.lower())
    ).first()
    if not user:
        teacher_by_emp = db.query(Teacher).filter(
            func.upper(Teacher.employee_id) == login_id.upper()
        ).first()
        if teacher_by_emp:
            user = teacher_by_emp.user
    return user


def create_password_reset_token_for_user(db: Session, user: User) -> str:
    """Create a single-use expiring reset token; store only its SHA-256 hash in the database."""
    now = datetime.utcnow()
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used_at.is_(None)
    ).update({"used_at": now})

    raw_token = secrets.token_urlsafe(32)
    token_row = PasswordResetToken(
        user_id=user.id,
        token_hash=hash_reset_token(raw_token),
        expires_at=now + timedelta(minutes=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES),
    )
    db.add(token_row)
    db.flush()
    return raw_token


def _send_password_reset_email(recipient_email: str, reset_url: str, display_name: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = "University Remedial System - Password Reset Request"
    msg["From"] = settings.SMTP_FROM_EMAIL
    msg["To"] = recipient_email
    msg.set_content(
        f"Hello {display_name},\n\n"
        f"A password reset was requested for your University Academic Portal account.\n"
        f"Use the link below within {settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES} minutes to set a new password:\n\n"
        f"{reset_url}\n\n"
        f"If you did not request this, you can safely ignore this email."
    )

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
        if settings.SMTP_USE_TLS:
            server.starttls()
        server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(msg)


def _handle_student_registration_or_activation(
    req: StudentRegisterRequest,
    db: Session,
    require_activation_token: bool = False,
):
    if req.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Role assignment or privilege escalation is not permitted."
        )
    if req.role is not None and req.role.strip() and req.role.strip().upper() != "STUDENT":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Role assignment or privilege escalation is not permitted."
        )

    usn_norm = req.usn.strip().upper()
    name_clean = " ".join(req.name.strip().split())
    email_norm = req.email.strip().lower()

    if not name_clean:
        raise HTTPException(status_code=400, detail="Full name is required.")
    if not _is_valid_email(email_norm):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if req.password != req.confirm_password:
        raise HTTPException(status_code=400, detail="Password and confirmation do not match.")

    pwd_err = validate_password_strength(req.password)
    if pwd_err:
        raise HTTPException(status_code=400, detail=pwd_err)

    student = db.query(Student).filter(func.upper(Student.usn) == usn_norm).first()
    if not student:
        raise HTTPException(
            status_code=404,
            detail="Your student record was not found. Please contact your teacher or administrator."
        )

    if _normalize_name(name_clean) != _normalize_name(student.name):
        raise HTTPException(
            status_code=400,
            detail="Student details do not match university records. Verify your USN and full name."
        )

    existing_user = student.user or db.query(User).filter(func.upper(User.username) == usn_norm).first()

    if existing_user:
        if existing_user.role != "STUDENT":
            raise HTTPException(
                status_code=403,
                detail="Cannot link or register using a non-student account."
            )

        if not existing_user.must_change_password:
            raise HTTPException(
                status_code=409,
                detail="This USN is already registered. Please sign in or use Forgot Password."
            )

        # Auto-provisioned student account awaiting first-time activation
        if not req.temporary_password:
            return JSONResponse(
                status_code=409,
                content={
                    "detail": (
                        "An account for this USN was automatically provisioned during marksheet upload. "
                        "Enter the one-time temporary password provided by your teacher to activate it."
                    ),
                    "code": "ACTIVATION_REQUIRED",
                },
            )

        if not verify_password(req.temporary_password, existing_user.hashed_password):
            raise HTTPException(status_code=400, detail="Invalid temporary password.")

        if req.password == req.temporary_password:
            raise HTTPException(
                status_code=400,
                detail="New password must be different from your temporary password."
            )

        duplicate_email = db.query(User).filter(
            User.id != existing_user.id,
            (func.lower(User.email) == email_norm) | (func.lower(User.username) == email_norm)
        ).first()
        if duplicate_email:
            raise HTTPException(status_code=400, detail="An account with this email already exists.")

        existing_user.email = email_norm
        existing_user.hashed_password = get_password_hash(req.password)
        existing_user.must_change_password = False
        existing_user.is_active = True
        student.user_id = existing_user.id
        student.email = email_norm
        db.commit()

        return JSONResponse(
            status_code=200,
            content={
                "message": "Student account activated successfully. You can now sign in with your USN or email.",
                "username": existing_user.username,
                "usn": student.usn,
                "name": student.name,
                "email": existing_user.email,
                "activated": True,
            },
        )

    if require_activation_token:
        raise HTTPException(
            status_code=404,
            detail="No pending temporary account was found for this USN. Please use Student Sign Up."
        )

    duplicate_email = db.query(User).filter(
        (func.lower(User.email) == email_norm) | (func.lower(User.username) == email_norm)
    ).first()
    if duplicate_email:
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    new_user = User(
        username=student.usn.strip().upper(),
        email=email_norm,
        hashed_password=get_password_hash(req.password),
        role="STUDENT",
        is_active=True,
        is_admin=False,
        must_change_password=False,
    )
    db.add(new_user)
    db.flush()

    student.user_id = new_user.id
    student.email = email_norm
    db.commit()

    return JSONResponse(
        status_code=201,
        content={
            "message": "Student registration successful. You can now sign in with your USN or email.",
            "username": new_user.username,
            "usn": student.usn,
            "name": student.name,
            "email": new_user.email,
            "activated": False,
        },
    )


@router.post("/login", response_model=Token)
def login(login_req: LoginRequest, db: Session = Depends(get_db)):
    login_id = login_req.username.strip()
    user = _find_user_by_identifier(db, login_id)

    if not user or not verify_password(login_req.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username/USN or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if user.role == "TEACHER" and user.teacher_profile:
        approval_status = (user.teacher_profile.approval_status or "APPROVED").upper()
        if approval_status == "PENDING":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your teacher account is pending administrator approval.",
            )
        if approval_status == "REJECTED":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your teacher registration was rejected. Please contact an administrator.",
            )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive. Please contact administration.",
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
        name=name,
        is_admin=bool(user.is_admin or user.role == "ADMIN"),
        must_change_password=bool(user.must_change_password)
    )


@router.post("/register/student")
def register_student(req: StudentRegisterRequest, db: Session = Depends(get_db)):
    try:
        return _handle_student_registration_or_activation(req, db, require_activation_token=False)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.post("/activate-student")
def activate_student(req: StudentRegisterRequest, db: Session = Depends(get_db)):
    try:
        return _handle_student_registration_or_activation(req, db, require_activation_token=True)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.post("/register/teacher", status_code=status.HTTP_201_CREATED)
def register_teacher(req: TeacherRegisterRequest, db: Session = Depends(get_db)):
    if req.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator self-registration or privilege escalation is not permitted."
        )
    if req.role is not None and req.role.strip() and req.role.strip().upper() != "TEACHER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Role assignment or privilege escalation is not permitted."
        )

    name_clean = " ".join(req.name.strip().split())
    emp_id_clean = req.employee_id.strip().upper()
    dept_clean = " ".join(req.department.strip().split())
    email_norm = req.email.strip().lower()

    if not name_clean:
        raise HTTPException(status_code=400, detail="Full name is required.")
    if not emp_id_clean:
        raise HTTPException(status_code=400, detail="Employee ID is required.")
    if not dept_clean:
        raise HTTPException(status_code=400, detail="Department is required.")
    if not _is_valid_email(email_norm):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if req.password != req.confirm_password:
        raise HTTPException(status_code=400, detail="Password and confirmation do not match.")

    pwd_err = validate_password_strength(req.password)
    if pwd_err:
        raise HTTPException(status_code=400, detail=pwd_err)

    existing_emp = db.query(Teacher).filter(func.upper(Teacher.employee_id) == emp_id_clean).first()
    existing_emp_user = db.query(User).filter(func.upper(User.username) == emp_id_clean).first()
    if existing_emp or existing_emp_user:
        raise HTTPException(status_code=400, detail="Employee ID is already registered.")

    existing_email = db.query(User).filter(
        (func.lower(User.email) == email_norm) | (func.lower(User.username) == email_norm)
    ).first()
    if existing_email:
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    try:
        user = User(
            username=email_norm,
            email=email_norm,
            hashed_password=get_password_hash(req.password),
            role="TEACHER",
            is_active=True,
            is_admin=False,
            must_change_password=False,
        )
        db.add(user)
        db.flush()

        teacher = Teacher(
            user_id=user.id,
            name=name_clean,
            department=dept_clean,
            employee_id=emp_id_clean,
            approval_status="PENDING",
        )
        db.add(teacher)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Registration submitted successfully. Your teacher account is pending administrator approval.",
        "teacher_id": teacher.id,
        "employee_id": teacher.employee_id,
        "email": user.email,
        "approval_status": teacher.approval_status,
    }


@router.post("/change-password")
def change_password(
    req: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if not verify_password(req.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect."
        )

    new_pwd = req.new_password
    pwd_err = validate_password_strength(new_pwd)
    if pwd_err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=pwd_err)

    if new_pwd == req.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from your current password."
        )

    current_user.hashed_password = get_password_hash(new_pwd)
    current_user.must_change_password = False
    db.commit()

    return {
        "message": "Password changed successfully",
        "must_change_password": False
    }


@router.post("/forgot-password")
def forgot_password(req: ForgotPasswordRequest, db: Session = Depends(get_db)):
    if not settings.is_smtp_configured():
        return {
            "email_configured": False,
            "email_sent": False,
            "required_config": [
                "SMTP_HOST",
                "SMTP_PORT",
                "SMTP_USER",
                "SMTP_PASSWORD",
                "SMTP_FROM_EMAIL",
            ],
            "message": (
                "Email delivery is not configured on this server (missing SMTP_HOST, SMTP_PORT, "
                "SMTP_USER, SMTP_PASSWORD, or SMTP_FROM_EMAIL). No reset email was sent. "
                "Please ask an administrator or faculty member to generate a one-time temporary password, "
                "or configure SMTP settings to enable self-service password reset links."
            ),
        }

    user = _find_user_by_identifier(db, req.identifier)
    eligible = bool(
        user
        and user.is_active
        and user.email
        and not (
            user.role == "TEACHER"
            and user.teacher_profile
            and user.teacher_profile.approval_status == "REJECTED"
        )
    )

    if eligible:
        try:
            raw_token = create_password_reset_token_for_user(db, user)
            display_name = user.username
            if user.student_profile:
                display_name = user.student_profile.name
            elif user.teacher_profile:
                display_name = user.teacher_profile.name
            reset_url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?token={raw_token}"
            _send_password_reset_email(user.email, reset_url, display_name)
            db.commit()
        except Exception as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Unable to deliver password reset email via configured SMTP server."
            ) from exc

    return {
        "email_configured": True,
        "email_sent": True,
        "message": "If a matching active account with a registered email exists, password reset instructions have been sent.",
    }


@router.post("/reset-password")
def reset_password_with_token(req: ResetPasswordConfirmRequest, db: Session = Depends(get_db)):
    if req.new_password != req.confirm_password:
        raise HTTPException(status_code=400, detail="New password and confirmation do not match.")

    pwd_err = validate_password_strength(req.new_password)
    if pwd_err:
        raise HTTPException(status_code=400, detail=pwd_err)

    token_hash = hash_reset_token(req.token.strip())
    now = datetime.utcnow()
    token_row = db.query(PasswordResetToken).filter(
        PasswordResetToken.token_hash == token_hash
    ).first()

    if not token_row or token_row.used_at is not None or token_row.expires_at <= now:
        raise HTTPException(
            status_code=400,
            detail="Invalid or expired password reset token."
        )

    user = token_row.user
    if not user or not user.is_active:
        raise HTTPException(
            status_code=400,
            detail="Invalid or expired password reset token."
        )

    user.hashed_password = get_password_hash(req.new_password)
    user.must_change_password = False
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used_at.is_(None)
    ).update({"used_at": now})
    db.commit()

    return {"message": "Password has been reset successfully. You can now sign in with your new password."}


@router.get("/me")
def get_current_user_info(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile_data = {
        "id": current_user.id,
        "username": current_user.username,
        "email": current_user.email,
        "role": current_user.role,
        "is_admin": bool(current_user.is_admin or current_user.role == "ADMIN"),
        "must_change_password": bool(current_user.must_change_password),
    }
    if current_user.role == "TEACHER" and current_user.teacher_profile:
        profile_data["name"] = current_user.teacher_profile.name
        profile_data["department"] = current_user.teacher_profile.department
        profile_data["employee_id"] = current_user.teacher_profile.employee_id
        profile_data["approval_status"] = current_user.teacher_profile.approval_status
    elif current_user.role == "STUDENT" and current_user.student_profile:
        profile_data["name"] = current_user.student_profile.name
        profile_data["usn"] = current_user.student_profile.usn
        profile_data["department"] = current_user.student_profile.department
        profile_data["semester"] = current_user.student_profile.semester

    return profile_data
