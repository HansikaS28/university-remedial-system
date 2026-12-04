from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing import Optional, List, Dict, Any
from datetime import datetime

# Token Schemas
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    username: str
    name: str
    is_admin: bool = False
    must_change_password: bool = False

class TokenPayload(BaseModel):
    sub: Optional[str] = None
    role: Optional[str] = None

class LoginRequest(BaseModel):
    username: str # USN, username, email, or employee ID
    password: str

class StudentRegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    usn: str = Field(..., min_length=2, max_length=50)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=8)
    confirm_password: str = Field(..., min_length=8)
    temporary_password: Optional[str] = None
    role: Optional[str] = None
    is_admin: Optional[bool] = None

class TeacherRegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    employee_id: str = Field(..., min_length=2, max_length=50)
    email: str = Field(..., min_length=3, max_length=255)
    department: str = Field(..., min_length=1, max_length=100)
    password: str = Field(..., min_length=8)
    confirm_password: str = Field(..., min_length=8)
    role: Optional[str] = None
    is_admin: Optional[bool] = None

class ForgotPasswordRequest(BaseModel):
    identifier: str = Field(..., min_length=1, max_length=255)

class ResetPasswordConfirmRequest(BaseModel):
    token: str = Field(..., min_length=10)
    new_password: str = Field(..., min_length=8)
    confirm_password: str = Field(..., min_length=8)

class TeacherRegistrationResponse(BaseModel):
    id: int
    user_id: int
    name: str
    employee_id: Optional[str] = None
    email: Optional[str] = None
    department: str
    approval_status: str
    is_active: bool
    is_admin: bool = False
    created_at: Optional[datetime] = None
    reviewed_at: Optional[datetime] = None
    model_config = ConfigDict(from_attributes=True)

class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8, description="New password (minimum 8 characters)")

class ProvisionedCredential(BaseModel):
    student_id: int
    usn: str
    name: str
    username: str
    temporary_password: str
    must_change_password: bool = True

class ResetStudentPasswordResponse(BaseModel):
    student_id: int
    usn: str
    name: str
    username: str
    temporary_password: str
    must_change_password: bool = True
    message: str

# User & Profile Schemas
class UserBase(BaseModel):
    username: str
    email: Optional[str] = None
    role: str

class UserResponse(UserBase):
    id: int
    is_active: bool
    must_change_password: bool = False
    model_config = ConfigDict(from_attributes=True)

class TeacherProfile(BaseModel):
    id: int
    name: str
    department: str
    employee_id: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)

class StudentProfile(BaseModel):
    id: int
    usn: str
    name: str
    department: str
    semester: int
    email: Optional[str] = None
    phone: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)

# Subject Schemas
class SubjectBase(BaseModel):
    code: str
    name: str
    department: str = "Computer Science"
    semester: int = 5

class SubjectCreate(SubjectBase):
    pass

class SubjectResponse(SubjectBase):
    id: int
    min_marks: Optional[float] = 20.0
    max_marks: Optional[float] = 100.0
    model_config = ConfigDict(from_attributes=True)

# Eligibility Criteria Schemas
class EligibilityCriteriaUpdate(BaseModel):
    subject_id: int
    semester: int = 5
    min_marks: float = Field(..., ge=0, description="Minimum passing marks")
    max_marks: float = Field(default=100.0, gt=0, description="Maximum marks")

    @model_validator(mode="after")
    def validate_thresholds(self):
        if self.min_marks > self.max_marks:
            raise ValueError(
                f"Minimum passing marks ({self.min_marks}) cannot exceed maximum marks ({self.max_marks})."
            )
        return self

class EligibilityCriteriaResponse(BaseModel):
    id: int
    subject_id: int
    subject_code: str
    subject_name: str
    semester: int
    min_marks: float
    max_marks: float
    model_config = ConfigDict(from_attributes=True)

# Marksheet Extraction & Preview
class ExtractedRecord(BaseModel):
    usn: str
    name: str
    subject: str = ""
    marks: float = 0.0
    max_marks: Optional[float] = Field(default=None, gt=0)
    department: Optional[str] = "Computer Science"
    semester: Optional[int] = 5
    is_duplicate: bool = False
    validation_errors: List[str] = []
    status: Optional[str] = None
    marks_dict: Optional[Dict[str, float]] = None

class MarksheetPreviewResponse(BaseModel):
    filename: str
    file_type: str
    detected_subjects: List[str]
    total_records: int
    unique_students: int = 0
    records: List[ExtractedRecord]
    has_errors: bool
    error_summary: List[str] = []
    default_criteria: Dict[str, float] = {}
    detected_max_marks: Dict[str, float] = {}

class ConfirmMarksheetRequest(BaseModel):
    filename: str
    file_type: str
    records: List[ExtractedRecord]
    criteria: Dict[str, float] # subject_name -> min_marks
    max_marks_map: Dict[str, float] = {} # subject_name -> max_marks
    default_max_marks: Optional[float] = Field(default=None, gt=0)

# Marks Analysis & Segregation
class StudentSubjectMarkDetail(BaseModel):
    subject_code: str
    subject_name: str
    marks_obtained: float
    max_marks: float
    min_criteria: float
    status: str # ELIGIBLE or REMEDIAL REQUIRED

class StudentMarksResponse(BaseModel):
    student_id: int
    usn: str
    name: str
    department: str
    semester: int
    marks: List[StudentSubjectMarkDetail]
    total_subjects: int
    eligible_count: int
    remedial_count: int
    is_fully_eligible: bool

class SubjectRemedialStudent(BaseModel):
    student_id: int
    usn: str
    name: str
    department: str
    semester: int
    marks_obtained: float
    max_marks: float
    min_criteria: float
    deficit: float

class SubjectRemedialList(BaseModel):
    subject_code: str
    subject_name: str
    min_criteria: float
    max_marks: float = 100.0
    total_remedial_students: int
    students: List[SubjectRemedialStudent]

# Dashboard Stats
class TeacherDashboardStats(BaseModel):
    total_students: int
    eligible_students: int
    remedial_students: int
    total_subjects: int
    subject_breakdown: List[Dict[str, Any]]
    recent_uploads: List[Dict[str, Any]]
    assigned_classes: List[Dict[str, Any]] = []

# Timetable & Remedial Class
class RemedialClassBase(BaseModel):
    subject_id: int
    teacher_id: Optional[int] = None
    faculty_name: str = ""
    session_date: str # YYYY-MM-DD
    start_time: str # "10:00 AM" or "10:00"
    end_time: str # "11:00 AM" or "11:00"
    classroom: str = ""
    room_number: Optional[str] = None
    additional_instructions: Optional[str] = None
    is_published: bool = False

class RemedialClassCreate(RemedialClassBase):
    pass

class RemedialClassUpdate(BaseModel):
    subject_id: Optional[int] = None
    teacher_id: Optional[int] = None
    faculty_name: Optional[str] = None
    session_date: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    classroom: Optional[str] = None
    room_number: Optional[str] = None
    additional_instructions: Optional[str] = None
    is_published: Optional[bool] = None

class RemedialClassResponse(RemedialClassBase):
    id: int
    subject_code: str
    subject_name: str
    session_day: Optional[str] = None
    enrolled_student_count: int
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)

class ConflictDetail(BaseModel):
    conflict_type: str
    message: str
    conflicting_class_id: Optional[int] = None
    affected_students: List[str] = []

class ConflictWarning(BaseModel):
    has_conflict: bool
    conflict_type: Optional[str] = None
    message: Optional[str] = None
    conflicts: List[ConflictDetail] = []

# Admin University-Wide Management Schemas
class AdminTeacherSummary(BaseModel):
    id: int
    user_id: int
    name: str
    employee_id: Optional[str] = None
    email: Optional[str] = None
    department: str
    approval_status: str
    is_admin: bool = False
    subjects_count: int = 0
    total_students: int = 0
    remedial_students: int = 0
    uploaded_marksheets_count: int = 0
    timetables_count: int = 0
    assigned_subjects: List[str] = []

class ConsolidatedRemedialRecord(BaseModel):
    student_id: int
    usn: str
    student_name: str
    department: str
    semester: int
    subject_id: int
    subject_code: str
    subject_name: str
    marks_obtained: float
    max_marks: float
    min_criteria: float
    deficit: float
    teacher_id: Optional[int] = None
    faculty_name: str = "Not Assigned"
    remedial_class_id: Optional[int] = None
    session_date: Optional[str] = None
    session_day: str = "Not Assigned"
    start_time: Optional[str] = "Not Assigned"
    end_time: Optional[str] = "Not Assigned"
    timing: str = "Not Assigned"
    classroom: Optional[str] = "Not Assigned"
    room_number: str = "Not Assigned"
    is_published: bool = False

class ConsolidatedRemedialResponse(BaseModel):
    unique_student_count: int
    total_remedial_assignments: int
    records: List[ConsolidatedRemedialRecord]
    filter_options: Dict[str, Any] = {}
