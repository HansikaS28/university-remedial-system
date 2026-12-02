import pytest
import os
import sys

# Ensure backend root is in sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from fastapi.testclient import TestClient
from app.main import app
from app.services.marks_analyzer import MarksAnalyzerService
from app.services.file_parser import FileParserService
from app.services.timetable_service import TimetableService
from app.core.database import SessionLocal

@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c

def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}

def test_teacher_login_success(client):
    response = client.post("/api/v1/auth/login", json={
        "username": "teacher",
        "password": "teacher@123"
    })
    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "TEACHER"
    assert "access_token" in data
    assert data["username"] == "teacher"

def test_student_login_success(client):
    response = client.post("/api/v1/auth/login", json={
        "username": "1AB23CS001",
        "password": "1ab23cs001@123"
    })
    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "STUDENT"
    assert "access_token" in data
    assert data["username"] == "1AB23CS001"

def test_invalid_login(client):
    response = client.post("/api/v1/auth/login", json={
        "username": "teacher",
        "password": "wrongpassword"
    })
    assert response.status_code == 401

def test_eligibility_logic():
    # >= 20 is ELIGIBLE, < 20 is REMEDIAL REQUIRED
    assert MarksAnalyzerService.calculate_status(20.0, 20.0) == "ELIGIBLE"
    assert MarksAnalyzerService.calculate_status(25.0, 20.0) == "ELIGIBLE"
    assert MarksAnalyzerService.calculate_status(19.9, 20.0) == "REMEDIAL REQUIRED"
    assert MarksAnalyzerService.calculate_status(0.0, 20.0) == "REMEDIAL REQUIRED"
    assert MarksAnalyzerService.calculate_status(18.0, 20.0) == "REMEDIAL REQUIRED"

def test_teacher_dashboard_api(client):
    login_resp = client.post("/api/v1/auth/login", json={
        "username": "teacher",
        "password": "teacher@123"
    })
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    response = client.get("/api/v1/teacher/dashboard?semester=5", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total_students"] >= 5
    assert "subject_breakdown" in data
    assert len(data["subject_breakdown"]) >= 4

def test_student_dashboard_and_schedule(client):
    # Student 1AB23CS001 (Aarav Sharma)
    # Current marks: DBMS: 45 (Eligible), CN: 28 (Remedial), ADA: 16 (Remedial), AI: 28 (Eligible), Mathematics: 32 (Remedial)
    login_resp = client.post("/api/v1/auth/login", json={
        "username": "1AB23CS001",
        "password": "1ab23cs001@123"
    })
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Dashboard report
    dash_resp = client.get("/api/v1/student/dashboard", headers=headers)
    assert dash_resp.status_code == 200
    dash_data = dash_resp.json()
    assert dash_data["usn"] == "1AB23CS001"
    assert dash_data["remedial_count"] == 3
    assert dash_data["is_fully_eligible"] is False

    # Marks table
    marks_resp = client.get("/api/v1/student/marks", headers=headers)
    assert marks_resp.status_code == 200
    marks_data = marks_resp.json()
    statuses = {m["subject_code"]: m["status"] for m in marks_data}
    assert statuses.get("DBMS") == "ELIGIBLE"
    assert statuses.get("CN") == "REMEDIAL REQUIRED"
    assert statuses.get("ADA") == "REMEDIAL REQUIRED"
    assert statuses.get("AI") == "ELIGIBLE"
    assert statuses.get("Mathematics") == "REMEDIAL REQUIRED"

    # Schedule
    sched_resp = client.get("/api/v1/student/schedule", headers=headers)
    assert sched_resp.status_code == 200
    sched_data = sched_resp.json()
    assert sched_data["status"] == "SCHEDULED"
    assert len(sched_data["schedules"]) >= 1

def test_fully_eligible_student(client):
    # Student 1AB23CS002 (Priya) has high marks in all subjects
    login_resp = client.post("/api/v1/auth/login", json={
        "username": "1AB23CS002",
        "password": "1ab23cs002@123"
    })
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    sched_resp = client.get("/api/v1/student/schedule", headers=headers)
    assert sched_resp.status_code == 200
    sched_data = sched_resp.json()
    assert sched_data["status"] == "ALL_ELIGIBLE"
    assert "Congratulations" in sched_data["message"]

def test_file_parsers_sample_files():
    sample_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sample_files")
    
    # 1. Test Excel parse
    excel_path = os.path.join(sample_dir, "sample_marksheet.xlsx")
    preview_excel = FileParserService.parse_file(excel_path, "sample_marksheet.xlsx")
    assert preview_excel.total_records >= 5
    assert "DBMS" in preview_excel.detected_subjects

    # 2. Test CSV parse
    csv_path = os.path.join(sample_dir, "sample_marksheet.csv")
    preview_csv = FileParserService.parse_file(csv_path, "sample_marksheet.csv")
    assert preview_csv.total_records >= 5

    # 3. Test Word parse
    docx_path = os.path.join(sample_dir, "sample_marksheet.docx")
    preview_docx = FileParserService.parse_file(docx_path, "sample_marksheet.docx")
    assert preview_docx.total_records >= 5

    # 4. Test PDF parse
    pdf_path = os.path.join(sample_dir, "sample_marksheet.pdf")
    preview_pdf = FileParserService.parse_file(pdf_path, "sample_marksheet.pdf")
    assert preview_pdf.total_records >= 5

def test_timetable_conflict_detection():
    db = SessionLocal()
    try:
        conflict = TimetableService.check_conflicts(
            db=db,
            session_date="2026-12-05",
            start_time_str="10:30 AM",
            end_time_str="11:30 AM",
            classroom="Room 204",
            faculty_name="Prof. Different"
        )
        assert conflict.has_conflict is True
        assert conflict.conflict_type == "ROOM_CONFLICT"

        no_conflict = TimetableService.check_conflicts(
            db=db,
            session_date="2026-12-05",
            start_time_str="10:00 AM",
            end_time_str="11:00 AM",
            classroom="Room 999",
            faculty_name="Prof. Free"
        )
        assert no_conflict.has_conflict is False
    finally:
        db.close()

def test_production_seed_credential_guardrail(monkeypatch):
    """
    Verify that in production (ENVIRONMENT=production), seed_data() strictly requires
    INITIAL_TEACHER_USERNAME and INITIAL_TEACHER_PASSWORD, and refuses to use demo credentials.
    """
    from app.core.config import settings
    from app.utils.seed_data import seed_data

    # Simulate production mode with missing credentials
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "INITIAL_TEACHER_USERNAME", None)
    monkeypatch.setattr(settings, "INITIAL_TEACHER_PASSWORD", None)

    with pytest.raises(RuntimeError) as exc_info:
        seed_data()
    assert "Production startup check failed" in str(exc_info.value)
    assert "Refusing to create default demo credentials in production" in str(exc_info.value)

def test_production_seed_does_not_create_demo_students(monkeypatch):
    """
    Verify that in production (ENVIRONMENT=production), seed_data() creates the
    production teacher and core subjects, but does NOT create demo students, marks,
    or demo remedial classes.
    """
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.config import settings
    from app.core.database import Base
    from app.models.models import User, Student, StudentMark, Subject
    from app.utils.seed_data import seed_data

    # Use an isolated in-memory SQLite database
    test_engine = create_engine("sqlite:///:memory:")
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "INITIAL_TEACHER_USERNAME", "prod_admin")
    monkeypatch.setattr(settings, "INITIAL_TEACHER_PASSWORD", "SuperSecureProdPass!2026")
    monkeypatch.setattr(settings, "INITIAL_TEACHER_EMAIL", "admin@university.edu")
    monkeypatch.setattr("app.utils.seed_data.engine", test_engine)
    monkeypatch.setattr("app.utils.seed_data.SessionLocal", TestSession)

    seed_data()

    db = TestSession()
    try:
        # Teacher is created
        teacher_user = db.query(User).filter(User.username == "prod_admin").first()
        assert teacher_user is not None
        assert teacher_user.role == "TEACHER"

        # Demo teacher was NOT created
        demo_teacher = db.query(User).filter(User.username == "teacher").first()
        assert demo_teacher is None

        # Core subjects are initialized
        subjects = db.query(Subject).all()
        assert len(subjects) >= 4

        # ZERO demo students or student marks created in production
        student_count = db.query(Student).count()
        assert student_count == 0

        marks_count = db.query(StudentMark).count()
        assert marks_count == 0
    finally:
        db.close()

def test_configurable_max_marks_parser_and_bounds():
    """Verify file parser supports optional Max Marks column (50, 80, 100) and validates bounds."""
    import pandas as pd

    df = pd.DataFrame([
        {"USN": "1AB23CS010", "Student Name": "Kiran", "Subject": "Physics", "Marks": 24, "Max Marks": 50},
        {"USN": "1AB23CS010", "Student Name": "Kiran", "Subject": "Chemistry", "Marks": 64, "Max Marks": 80},
        {"USN": "1AB23CS010", "Student Name": "Kiran", "Subject": "Biology", "Marks": 29, "Max Marks": 100},
        {"USN": "1AB23CS011", "Student Name": "Neha", "Subject": "Physics", "Marks": 60, "Max Marks": 50},  # Exceeds 50!
    ])

    preview = FileParserService._parse_dataframe(df, "mixed_exams.xlsx", "excel")
    assert preview.detected_max_marks["Physics"] == 50.0
    assert preview.detected_max_marks["Chemistry"] == 80.0
    assert preview.detected_max_marks["Biology"] == 100.0
    assert preview.records[0].max_marks == 50.0
    assert preview.records[1].max_marks == 80.0
    assert preview.records[2].max_marks == 100.0
    assert preview.has_errors is True
    assert any("exceed maximum marks (50.0)" in err for err in preview.records[3].validation_errors)

def test_configurable_max_marks_evaluation_and_roster():
    """
    Verify marksheets with 50, 80, and 100 max marks retain their actual max_marks,
    evaluate eligibility against configured thresholds, and propagate to reports and rosters.
    """
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.database import Base
    from app.models.models import EligibilityCriteria, Student, StudentMark

    test_engine = create_engine("sqlite:///:memory:")
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestSession()

    try:
        records = [
            {"usn": "1AB23CS101", "name": "Student One", "subject": "Exam50", "marks": 19.0, "max_marks": 50.0, "semester": 5},
            {"usn": "1AB23CS102", "name": "Student Two", "subject": "Exam50", "marks": 20.0, "max_marks": 50.0, "semester": 5},
            {"usn": "1AB23CS101", "name": "Student One", "subject": "Exam80", "marks": 31.0, "max_marks": 80.0, "semester": 5},
            {"usn": "1AB23CS102", "name": "Student Two", "subject": "Exam80", "marks": 65.0, "max_marks": 80.0, "semester": 5},
            {"usn": "1AB23CS101", "name": "Student One", "subject": "Exam100", "marks": 24.0, "max_marks": 100.0, "semester": 5},
            {"usn": "1AB23CS102", "name": "Student Two", "subject": "Exam100", "marks": 45.0, "max_marks": 100.0, "semester": 5},
        ]
        criteria_map = {"Exam50": 20.0, "Exam80": 32.0, "Exam100": 30.0}
        max_marks_map = {"Exam50": 50.0, "Exam80": 80.0, "Exam100": 100.0}

        res = MarksAnalyzerService.evaluate_and_save_marks(
            db=db,
            records=records,
            criteria_map=criteria_map,
            max_marks_map=max_marks_map
        )
        assert res["processed_students"] == 2
        assert res["total_evaluations"] == 6

        # Verify Student One report retains 50, 80, 100 and statuses
        s1 = db.query(Student).filter(Student.usn == "1AB23CS101").first()
        r1 = MarksAnalyzerService.get_student_report(db, s1.id)
        by_sub = {m.subject_code: m for m in r1.marks}
        assert by_sub["Exam50"].max_marks == 50.0
        assert by_sub["Exam50"].status == "REMEDIAL REQUIRED"
        assert by_sub["Exam80"].max_marks == 80.0
        assert by_sub["Exam80"].status == "REMEDIAL REQUIRED"
        assert by_sub["Exam100"].max_marks == 100.0
        assert by_sub["Exam100"].status == "REMEDIAL REQUIRED"

        # Verify Student Two is fully eligible with exact max_marks
        s2 = db.query(Student).filter(Student.usn == "1AB23CS102").first()
        r2 = MarksAnalyzerService.get_student_report(db, s2.id)
        assert r2.is_fully_eligible is True
        assert {m.subject_code: m.max_marks for m in r2.marks} == {"Exam50": 50.0, "Exam80": 80.0, "Exam100": 100.0}

        # Verify Remedial Roster carries actual max_marks & deficit
        rosters = {l.subject_code: l for l in MarksAnalyzerService.get_subject_remedial_lists(db, semester=5)}
        assert rosters["Exam50"].students[0].max_marks == 50.0
        assert rosters["Exam50"].students[0].deficit == 1.0
        assert rosters["Exam80"].students[0].max_marks == 80.0
        assert rosters["Exam80"].students[0].deficit == 1.0
        assert rosters["Exam100"].students[0].max_marks == 100.0
        assert rosters["Exam100"].students[0].deficit == 6.0
    finally:
        db.close()

def test_configurable_max_marks_validation_rejects_invalid():
    """Verify invalid passing thresholds and out-of-range marks are rejected cleanly."""
    from pydantic import ValidationError
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.database import Base
    from app.schemas.schemas import EligibilityCriteriaUpdate

    # Schema rejects passing marks > max marks
    with pytest.raises(ValidationError):
        EligibilityCriteriaUpdate(subject_id=1, semester=5, min_marks=60.0, max_marks=50.0)

    # Schema rejects max_marks <= 0
    with pytest.raises(ValidationError):
        EligibilityCriteriaUpdate(subject_id=1, semester=5, min_marks=0.0, max_marks=0.0)

    test_engine = create_engine("sqlite:///:memory:")
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestSession()

    try:
        # Reject threshold exceeding max_marks
        with pytest.raises(ValueError):
            MarksAnalyzerService.evaluate_and_save_marks(
                db=db,
                records=[{"usn": "1AB23CS201", "name": "Test", "subject": "Sub80", "marks": 40.0}],
                criteria_map={"Sub80": 90.0},
                max_marks_map={"Sub80": 80.0}
            )

        # Reject student mark exceeding actual max_marks
        with pytest.raises(ValueError):
            MarksAnalyzerService.evaluate_and_save_marks(
                db=db,
                records=[{"usn": "1AB23CS201", "name": "Test", "subject": "Sub50", "marks": 55.0}],
                criteria_map={"Sub50": 20.0},
                max_marks_map={"Sub50": 50.0}
            )
    finally:
        db.close()

def test_unconfigured_max_marks_fallback_defaults_aligned():
    """Verify unconfigured max_marks fallback defaults are aligned consistently to 100.0."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.database import Base
    from app.models.models import EligibilityCriteria, StudentMark, Subject
    from app.schemas.schemas import SubjectResponse, SubjectRemedialList

    assert EligibilityCriteria.__table__.c.max_marks.default.arg == 100.0
    assert StudentMark.__table__.c.max_marks.default.arg == 100.0
    assert SubjectResponse(id=1, code="SUB1", name="Subject 1").max_marks == 100.0

    test_engine = create_engine("sqlite:///:memory:")
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestSession()

    try:
        sub = Subject(code="NOCRT", name="No Criteria Subject", semester=5)
        db.add(sub)
        db.commit()

        rosters = MarksAnalyzerService.get_subject_remedial_lists(db, semester=5)
        assert len(rosters) == 1
        assert isinstance(rosters[0], SubjectRemedialList)
        assert rosters[0].max_marks == 100.0
    finally:
        db.close()

if __name__ == "__main__":
    pytest.main(["-v", __file__])

