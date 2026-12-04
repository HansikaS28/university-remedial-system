from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import expression
from datetime import datetime
from app.core.database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, index=True, nullable=False) # USN for student, email/username for teacher
    email = Column(String(255), unique=True, index=True, nullable=True)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(50), nullable=False, default="STUDENT") # TEACHER, STUDENT, or ADMIN
    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, nullable=False, default=False, server_default=expression.false())
    must_change_password = Column(Boolean, nullable=False, default=False, server_default=expression.false())
    created_at = Column(DateTime, default=datetime.utcnow)

    teacher_profile = relationship(
        "Teacher",
        back_populates="user",
        foreign_keys="Teacher.user_id",
        uselist=False,
        cascade="all, delete-orphan"
    )
    student_profile = relationship(
        "Student",
        back_populates="user",
        foreign_keys="Student.user_id",
        uselist=False,
        cascade="all, delete-orphan"
    )
    password_reset_tokens = relationship(
        "PasswordResetToken",
        back_populates="user",
        cascade="all, delete-orphan"
    )


class Teacher(Base):
    __tablename__ = "teachers"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    name = Column(String(150), nullable=False)
    department = Column(String(100), nullable=False, default="Computer Science")
    employee_id = Column(String(50), unique=True, index=True, nullable=True)
    approval_status = Column(String(30), nullable=False, default="APPROVED", server_default="APPROVED") # PENDING, APPROVED, REJECTED
    created_at = Column(DateTime, nullable=True, default=datetime.utcnow)
    reviewed_at = Column(DateTime, nullable=True)
    reviewed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    user = relationship("User", back_populates="teacher_profile", foreign_keys=[user_id])
    reviewed_by = relationship("User", foreign_keys=[reviewed_by_user_id])
    remedial_classes = relationship("RemedialClass", back_populates="teacher")
    uploaded_marksheets = relationship("MarksheetUpload", back_populates="teacher")


class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=True)
    usn = Column(String(50), unique=True, index=True, nullable=False) # e.g., 1AB23CS001
    name = Column(String(150), nullable=False)
    department = Column(String(100), nullable=False, default="Computer Science")
    semester = Column(Integer, nullable=False, default=5)
    email = Column(String(255), nullable=True)
    phone = Column(String(20), nullable=True)

    user = relationship("User", back_populates="student_profile", foreign_keys=[user_id])
    marks = relationship("StudentMark", back_populates="student", cascade="all, delete-orphan")
    enrollments = relationship("RemedialEnrollment", back_populates="student", cascade="all, delete-orphan")


class PasswordResetToken(Base):
    """Single-use expiring password reset token (stored only as SHA-256 hash)."""
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(128), unique=True, index=True, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="password_reset_tokens")


class Subject(Base):
    __tablename__ = "subjects"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(50), unique=True, index=True, nullable=False) # e.g. CS501, DBMS
    name = Column(String(150), nullable=False) # e.g. Database Management Systems
    department = Column(String(100), nullable=False, default="Computer Science")
    semester = Column(Integer, nullable=False, default=5)
    teacher_id = Column(Integer, ForeignKey("teachers.id", ondelete="SET NULL"), nullable=True)

    assigned_teacher = relationship("Teacher", foreign_keys=[teacher_id])
    criteria = relationship("EligibilityCriteria", back_populates="subject", cascade="all, delete-orphan")
    marks = relationship("StudentMark", back_populates="subject", cascade="all, delete-orphan")
    remedial_classes = relationship("RemedialClass", back_populates="subject", cascade="all, delete-orphan")


class EligibilityCriteria(Base):
    __tablename__ = "eligibility_criteria"

    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    semester = Column(Integer, nullable=False, default=5)
    min_marks = Column(Float, nullable=False, default=20.0)
    max_marks = Column(Float, nullable=False, default=100.0)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (UniqueConstraint('subject_id', 'semester', name='uix_subject_semester'),)

    subject = relationship("Subject", back_populates="criteria")


class MarksheetUpload(Base):
    __tablename__ = "marksheet_uploads"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), nullable=False)
    file_type = Column(String(50), nullable=False) # excel, csv, pdf, docx
    upload_date = Column(DateTime, default=datetime.utcnow)
    uploaded_by_teacher_id = Column(Integer, ForeignKey("teachers.id", ondelete="SET NULL"), nullable=True)
    total_records = Column(Integer, default=0)
    status = Column(String(50), default="COMPLETED") # PENDING, PROCESSED, COMPLETED, FAILED

    teacher = relationship("Teacher", back_populates="uploaded_marksheets")
    marks = relationship("StudentMark", back_populates="marksheet")
    records = relationship("MarksheetRecord", back_populates="marksheet", cascade="all, delete-orphan")


class MarksheetRecord(Base):
    """Immutable per-upload mark record preserving historical marksheet batches."""
    __tablename__ = "marksheet_records"

    id = Column(Integer, primary_key=True, index=True)
    marksheet_id = Column(Integer, ForeignKey("marksheet_uploads.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    marks_obtained = Column(Float, nullable=False)
    max_marks = Column(Float, nullable=False, default=100.0)
    min_criteria = Column(Float, nullable=False, default=40.0)
    status = Column(String(50), nullable=False, default="PENDING") # ELIGIBLE or REMEDIAL REQUIRED
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (UniqueConstraint('marksheet_id', 'student_id', 'subject_id', name='uix_marksheet_student_subject'),)

    marksheet = relationship("MarksheetUpload", back_populates="records")
    student = relationship("Student")
    subject = relationship("Subject")


class StudentMark(Base):
    __tablename__ = "student_marks"

    id = Column(Integer, primary_key=True, index=True)
    marksheet_id = Column(Integer, ForeignKey("marksheet_uploads.id", ondelete="SET NULL"), nullable=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    marks_obtained = Column(Float, nullable=False)
    max_marks = Column(Float, nullable=False, default=100.0)
    status = Column(String(50), nullable=False, default="PENDING") # ELIGIBLE or REMEDIAL REQUIRED
    evaluated_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (UniqueConstraint('student_id', 'subject_id', name='uix_student_subject'),)

    student = relationship("Student", back_populates="marks")
    subject = relationship("Subject", back_populates="marks")
    marksheet = relationship("MarksheetUpload", back_populates="marks")


class RemedialClass(Base):
    __tablename__ = "remedial_classes"

    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    teacher_id = Column(Integer, ForeignKey("teachers.id", ondelete="SET NULL"), nullable=True)
    faculty_name = Column(String(150), nullable=False)
    session_date = Column(String(50), nullable=False) # e.g. "2026-12-05"
    start_time = Column(String(50), nullable=False) # e.g. "10:00 AM"
    end_time = Column(String(50), nullable=False) # e.g. "11:00 AM"
    classroom = Column(String(100), nullable=False) # e.g. "Room 204"
    additional_instructions = Column(Text, nullable=True)
    is_published = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    subject = relationship("Subject", back_populates="remedial_classes")
    teacher = relationship("Teacher", back_populates="remedial_classes")
    enrollments = relationship("RemedialEnrollment", back_populates="remedial_class", cascade="all, delete-orphan")


class RemedialEnrollment(Base):
    __tablename__ = "remedial_enrollments"

    id = Column(Integer, primary_key=True, index=True)
    remedial_class_id = Column(Integer, ForeignKey("remedial_classes.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    attendance_status = Column(String(50), default="ENROLLED") # ENROLLED, PRESENT, ABSENT

    __table_args__ = (UniqueConstraint('remedial_class_id', 'student_id', name='uix_class_student'),)

    remedial_class = relationship("RemedialClass", back_populates="enrollments")
    student = relationship("Student", back_populates="enrollments")
