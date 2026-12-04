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

def test_latest_upload_roster_isolation_and_history_preservation():
    """
    Verify that after uploading and confirming a second marksheet:
    1. Master Remedial Roster, Student Performance Directory, Dashboard Stats, and
       Timetable enrollments reflect ONLY the latest confirmed upload batch.
    2. All historical MarksheetUpload and MarksheetRecord rows from the first upload
       remain intact in the database without being deleted or overwritten.
    3. Student dashboard/report reflects the latest batch without mixing previous batches.
    """
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.database import Base
    from app.models.models import (
        User, Teacher, MarksheetUpload, MarksheetRecord, Student, Subject, RemedialClass, RemedialEnrollment
    )
    from app.api.endpoints.teacher import list_students

    test_engine = create_engine("sqlite:///:memory:")
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestSession()

    try:
        t_user = User(username="t1", hashed_password="x", role="TEACHER", is_active=True)
        db.add(t_user)
        db.flush()
        teacher = Teacher(user_id=t_user.id, name="Prof. Test", department="CS", employee_id="EMP99")
        db.add(teacher)
        db.commit()

        # Upload 1: Batch 1 (DBMS out of 100 min 40, CN out of 50 min 20)
        up1 = MarksheetUpload(
            filename="batch1.xlsx",
            file_type="excel",
            uploaded_by_teacher_id=teacher.id,
            total_records=4,
            status="COMPLETED"
        )
        db.add(up1)
        db.flush()

        batch1_records = [
            {"usn": "1AB23CS901", "name": "Alice Batch1", "subject": "DBMS", "marks": 25.0, "max_marks": 100.0, "semester": 5},
            {"usn": "1AB23CS901", "name": "Alice Batch1", "subject": "CN", "marks": 14.0, "max_marks": 50.0, "semester": 5},
            {"usn": "1AB23CS902", "name": "Bob Both", "subject": "DBMS", "marks": 30.0, "max_marks": 100.0, "semester": 5},
            {"usn": "1AB23CS902", "name": "Bob Both", "subject": "CN", "marks": 42.0, "max_marks": 50.0, "semester": 5},
        ]
        MarksAnalyzerService.evaluate_and_save_marks(
            db=db,
            records=batch1_records,
            criteria_map={"DBMS": 40.0, "CN": 20.0},
            marksheet_id=up1.id,
            max_marks_map={"DBMS": 100.0, "CN": 50.0}
        )

        # Verify Batch 1 roster before Upload 2
        rosters_b1 = {l.subject_code: l for l in MarksAnalyzerService.get_subject_remedial_lists(db, semester=5)}
        assert rosters_b1["DBMS"].total_remedial_students == 2
        assert rosters_b1["CN"].total_remedial_students == 1

        # Upload 2: Batch 2 (Overlapping DBMS out of 50 min 25 where Bob passes; new Physics out of 80 min 32)
        up2 = MarksheetUpload(
            filename="batch2.xlsx",
            file_type="excel",
            uploaded_by_teacher_id=teacher.id,
            total_records=4,
            status="COMPLETED"
        )
        db.add(up2)
        db.flush()

        batch2_records = [
            {"usn": "1AB23CS902", "name": "Bob Both", "subject": "DBMS", "marks": 35.0, "max_marks": 50.0, "semester": 5},
            {"usn": "1AB23CS902", "name": "Bob Both", "subject": "Physics", "marks": 55.0, "max_marks": 80.0, "semester": 5},
            {"usn": "1AB23CS903", "name": "Carol Batch2", "subject": "DBMS", "marks": 18.0, "max_marks": 50.0, "semester": 5},
            {"usn": "1AB23CS903", "name": "Carol Batch2", "subject": "Physics", "marks": 24.0, "max_marks": 80.0, "semester": 5},
        ]
        MarksAnalyzerService.evaluate_and_save_marks(
            db=db,
            records=batch2_records,
            criteria_map={"DBMS": 25.0, "Physics": 32.0},
            marksheet_id=up2.id,
            max_marks_map={"DBMS": 50.0, "Physics": 80.0}
        )

        # 1. Master Remedial Roster displays ONLY Batch 2 subjects and remedial students
        rosters_b2 = MarksAnalyzerService.get_subject_remedial_lists(db, semester=5)
        roster_map = {l.subject_code: l for l in rosters_b2}
        assert set(roster_map.keys()) == {"DBMS", "Physics"}  # CN from Batch 1 is NOT mixed in
        assert roster_map["DBMS"].total_remedial_students == 1
        assert roster_map["DBMS"].students[0].usn == "1AB23CS903"
        assert roster_map["DBMS"].students[0].marks_obtained == 18.0
        assert roster_map["DBMS"].students[0].max_marks == 50.0
        assert roster_map["DBMS"].students[0].min_criteria == 25.0
        assert roster_map["DBMS"].students[0].deficit == 7.0

        assert roster_map["Physics"].total_remedial_students == 1
        assert roster_map["Physics"].students[0].usn == "1AB23CS903"
        assert roster_map["Physics"].students[0].max_marks == 80.0
        assert roster_map["Physics"].students[0].min_criteria == 32.0
        assert roster_map["Physics"].students[0].deficit == 8.0

        # 2. Student Performance Directory shows ONLY Batch 2 students and Batch 2 subjects
        directory = list_students(semester=5, current_teacher=teacher, db=db)
        assert [s["usn"] for s in directory] == ["1AB23CS902", "1AB23CS903"]
        bob_dir = next(s for s in directory if s["usn"] == "1AB23CS902")
        assert [m["subject_code"] for m in bob_dir["marks"]] == ["DBMS", "Physics"]
        assert bob_dir["remedial_count"] == 0
        assert bob_dir["is_eligible"] is True

        # 3. Dashboard stats reflect ONLY Batch 2 while recent_uploads keeps both uploads
        stats = MarksAnalyzerService.get_dashboard_stats(db, semester=5)
        assert stats.total_students == 2
        assert stats.eligible_students == 1
        assert stats.remedial_students == 1
        assert stats.total_subjects == 2
        assert len(stats.recent_uploads) == 2

        # 4. Student report for Bob shows ONLY Batch 2 (DBMS 35/50 ELIGIBLE, Physics 55/80 ELIGIBLE)
        bob = db.query(Student).filter(Student.usn == "1AB23CS902").first()
        bob_report = MarksAnalyzerService.get_student_report(db, bob.id)
        assert bob_report.total_subjects == 2
        assert bob_report.remedial_count == 0
        assert {m.subject_code: (m.marks_obtained, m.max_marks, m.min_criteria, m.status) for m in bob_report.marks} == {
            "DBMS": (35.0, 50.0, 25.0, "ELIGIBLE"),
            "Physics": (55.0, 80.0, 32.0, "ELIGIBLE"),
        }

        # 5. Historical Batch 1 records remain safely preserved in marksheet_records
        hist_b1 = db.query(MarksheetRecord).filter(MarksheetRecord.marksheet_id == up1.id).all()
        assert len(hist_b1) == 4
        hist_b1_map = {(r.student.usn, r.subject.code): (r.marks_obtained, r.max_marks, r.min_criteria, r.status) for r in hist_b1}
        assert hist_b1_map[("1AB23CS901", "DBMS")] == (25.0, 100.0, 40.0, "REMEDIAL REQUIRED")
        assert hist_b1_map[("1AB23CS902", "DBMS")] == (30.0, 100.0, 40.0, "REMEDIAL REQUIRED")
        assert hist_b1_map[("1AB23CS901", "CN")] == (14.0, 50.0, 20.0, "REMEDIAL REQUIRED")

        # 6. Timetable enrollment sync enrolls ONLY Batch 2 remedial students for DBMS
        dbms_sub = db.query(Subject).filter(Subject.code == "DBMS").first()
        rem_cls = RemedialClass(
            subject_id=dbms_sub.id,
            teacher_id=teacher.id,
            faculty_name="Prof. Test",
            session_date="2026-12-10",
            start_time="10:00 AM",
            end_time="11:00 AM",
            classroom="Room 101",
            is_published=True
        )
        db.add(rem_cls)
        db.commit()
        db.refresh(rem_cls)

        TimetableService.sync_remedial_enrollments(db, rem_cls)
        enrolled_usns = [
            e.student.usn for e in db.query(RemedialEnrollment).filter(
                RemedialEnrollment.remedial_class_id == rem_cls.id
            ).all()
        ]
        assert enrolled_usns == ["1AB23CS903"]
    finally:
        db.close()

def test_legacy_uploads_without_marksheet_records_fallback():
    """
    Verify legacy uploads (MarksheetUpload + StudentMark.marksheet_id with ZERO
    MarksheetRecord rows) follow exact latest-batch isolation across teacher views
    and Student Portal get_student_report without mixing older upload batches.
    """
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from datetime import datetime, timedelta
    from app.core.database import Base
    from app.models.models import (
        User, Teacher, Student, Subject, EligibilityCriteria, MarksheetUpload, StudentMark
    )
    from app.api.endpoints.teacher import list_students

    test_engine = create_engine("sqlite:///:memory:")
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestSession()

    try:
        t_user = User(username="legacy_t", hashed_password="x", role="TEACHER", is_active=True)
        db.add(t_user)
        db.flush()
        teacher = Teacher(user_id=t_user.id, name="Legacy Prof", department="CS", employee_id="EMP_LEG")
        db.add(teacher)

        sub1 = Subject(code="DBMS", name="DBMS", semester=5)
        sub2 = Subject(code="CN", name="CN", semester=5)
        db.add_all([sub1, sub2])
        db.flush()
        db.add_all([
            EligibilityCriteria(subject_id=sub1.id, semester=5, min_marks=40.0, max_marks=100.0),
            EligibilityCriteria(subject_id=sub2.id, semester=5, min_marks=20.0, max_marks=50.0),
        ])

        u1 = User(username="1AB23CS701", hashed_password="x", role="STUDENT", is_active=True)
        u2 = User(username="1AB23CS702", hashed_password="x", role="STUDENT", is_active=True)
        db.add_all([u1, u2])
        db.flush()
        s1 = Student(user_id=u1.id, usn="1AB23CS701", name="Legacy One", semester=5)
        s2 = Student(user_id=u2.id, usn="1AB23CS702", name="Legacy Two", semester=5)
        db.add_all([s1, s2])
        db.flush()

        t0 = datetime(2026, 1, 1, 10, 0, 0)
        up1 = MarksheetUpload(filename="old1.xlsx", file_type="excel", uploaded_by_teacher_id=teacher.id, total_records=2, status="COMPLETED", upload_date=t0)
        up2 = MarksheetUpload(filename="old2.xlsx", file_type="excel", uploaded_by_teacher_id=teacher.id, total_records=1, status="COMPLETED", upload_date=t0 + timedelta(hours=1))
        db.add_all([up1, up2])
        db.flush()

        # Legacy StudentMark rows (no MarksheetRecord rows exist!)
        # s1 has DBMS from up1 and CN from up2 -> student report must ONLY show CN (up2), not mix DBMS!
        # s2 only has DBMS from up1 -> student report shows s2's own latest batch (up1)!
        db.add_all([
            StudentMark(marksheet_id=up1.id, student_id=s1.id, subject_id=sub1.id, marks_obtained=25.0, max_marks=100.0, status="REMEDIAL REQUIRED"),
            StudentMark(marksheet_id=up1.id, student_id=s2.id, subject_id=sub1.id, marks_obtained=30.0, max_marks=100.0, status="REMEDIAL REQUIRED"),
            StudentMark(marksheet_id=up2.id, student_id=s1.id, subject_id=sub2.id, marks_obtained=15.0, max_marks=50.0, status="REMEDIAL REQUIRED"),
        ])
        db.commit()

        # Teacher roster shows ONLY up2 (CN for s1)
        rosters = MarksAnalyzerService.get_subject_remedial_lists(db, semester=5)
        assert [l.subject_code for l in rosters] == ["CN"]
        assert [st.usn for st in rosters[0].students] == ["1AB23CS701"]

        # Student Performance Directory shows ONLY s1 in CN (up2)
        directory = list_students(semester=5, current_teacher=teacher, db=db)
        assert [s["usn"] for s in directory] == ["1AB23CS701"]
        assert [m["subject_code"] for m in directory[0]["marks"]] == ["CN"]

        # Student Portal report for s1 shows ONLY up2 (CN 15/50), NOT up1 (DBMS)
        r_s1 = MarksAnalyzerService.get_student_report(db, s1.id)
        assert [m.subject_code for m in r_s1.marks] == ["CN"]
        assert r_s1.remedial_count == 1

        # Student Portal report for s2 (not in up2) falls back cleanly to s2's own latest batch (up1)
        r_s2 = MarksAnalyzerService.get_student_report(db, s2.id)
        assert [m.subject_code for m in r_s2.marks] == ["DBMS"]
        assert r_s2.remedial_count == 1
    finally:
        db.close()

def test_confirm_marksheet_atomic_rollback_on_exception(monkeypatch):
    """
    Verify confirm_marksheet rolls back all database mutations (including MarksheetUpload,
    Student, StudentMark, MarksheetRecord) on both validation errors and unexpected exceptions.
    """
    from fastapi import HTTPException
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.database import Base
    from app.models.models import (
        User, Teacher, MarksheetUpload, MarksheetRecord, Student, StudentMark
    )
    from app.schemas.schemas import ConfirmMarksheetRequest, ExtractedRecord
    from app.api.endpoints.teacher import confirm_marksheet

    test_engine = create_engine("sqlite:///:memory:")
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestSession()

    try:
        t_user = User(username="rb_t", hashed_password="x", role="TEACHER", is_active=True)
        db.add(t_user)
        db.flush()
        teacher = Teacher(user_id=t_user.id, name="Rollback Prof", department="CS", employee_id="EMP_RB")
        db.add(teacher)
        db.commit()

        # Case 1: ValueError mid-processing (row 2 has marks > max_marks) rolls back everything
        bad_req = ConfirmMarksheetRequest(
            filename="bad.xlsx",
            file_type="excel",
            records=[
                ExtractedRecord(usn="1AB23CS801", name="Good Row", subject="DBMS", marks=30.0, max_marks=50.0),
                ExtractedRecord(usn="1AB23CS802", name="Bad Row", subject="DBMS", marks=75.0, max_marks=50.0),
            ],
            criteria={"DBMS": 20.0},
            max_marks_map={"DBMS": 50.0}
        )
        with pytest.raises(HTTPException) as exc_info:
            confirm_marksheet(req=bad_req, current_teacher=teacher, db=db)
        assert exc_info.value.status_code == 400
        assert db.query(MarksheetUpload).count() == 0
        assert db.query(MarksheetRecord).count() == 0
        assert db.query(Student).count() == 0
        assert db.query(StudentMark).count() == 0

        # Case 2: Unexpected RuntimeError during timetable sync rolls back entire upload transaction
        def boom(*args, **kwargs):
            raise RuntimeError("Simulated DB/sync crash")

        monkeypatch.setattr("app.api.endpoints.teacher.TimetableService.sync_enrollments_for_upload", boom)
        good_req = ConfirmMarksheetRequest(
            filename="crash.xlsx",
            file_type="excel",
            records=[
                ExtractedRecord(usn="1AB23CS803", name="Midway Student", subject="DBMS", marks=15.0, max_marks=50.0),
            ],
            criteria={"DBMS": 20.0},
            max_marks_map={"DBMS": 50.0}
        )
        with pytest.raises(RuntimeError, match="Simulated DB/sync crash"):
            confirm_marksheet(req=good_req, current_teacher=teacher, db=db)

        assert db.query(MarksheetUpload).count() == 0
        assert db.query(MarksheetRecord).count() == 0
        assert db.query(Student).count() == 0
        assert db.query(StudentMark).count() == 0
    finally:
        db.close()

def test_confirm_marksheet_syncs_existing_remedial_enrollments_safely():
    """
    Verify confirming a new marksheet automatically enrolls newly remedial students
    into existing remedial classes without deleting schedules, attendance, historical
    enrollments, or creating duplicate enrollments.
    """
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.database import Base
    from app.models.models import (
        User, Teacher, Student, Subject, RemedialClass, RemedialEnrollment, MarksheetUpload
    )
    from app.schemas.schemas import ConfirmMarksheetRequest, ExtractedRecord
    from app.api.endpoints.teacher import confirm_marksheet

    test_engine = create_engine("sqlite:///:memory:")
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestSession()

    try:
        t_user = User(username="tt_t", hashed_password="x", role="TEACHER", is_active=True)
        db.add(t_user)
        db.flush()
        teacher = Teacher(user_id=t_user.id, name="Schedule Prof", department="CS", employee_id="EMP_TT")
        db.add(teacher)
        db.commit()

        # Upload 1: S1 (remedial) and S2 (remedial)
        req1 = ConfirmMarksheetRequest(
            filename="u1.xlsx",
            file_type="excel",
            records=[
                ExtractedRecord(usn="1AB23CS601", name="Hist S1", subject="DBMS", marks=15.0, max_marks=50.0),
                ExtractedRecord(usn="1AB23CS602", name="Overlap S2", subject="DBMS", marks=12.0, max_marks=50.0),
            ],
            criteria={"DBMS": 20.0},
            max_marks_map={"DBMS": 50.0}
        )
        confirm_marksheet(req=req1, current_teacher=teacher, db=db)

        dbms = db.query(Subject).filter(Subject.code == "DBMS").first()
        rem_cls = RemedialClass(
            subject_id=dbms.id,
            teacher_id=teacher.id,
            faculty_name="Schedule Prof",
            session_date="2026-12-15",
            start_time="10:00 AM",
            end_time="11:00 AM",
            classroom="Room 301",
            is_published=True
        )
        db.add(rem_cls)
        db.commit()
        db.refresh(rem_cls)

        TimetableService.sync_remedial_enrollments(db, rem_cls)

        # Mark historical attendance on S1 and S2
        s1 = db.query(Student).filter(Student.usn == "1AB23CS601").first()
        s2 = db.query(Student).filter(Student.usn == "1AB23CS602").first()
        e1 = db.query(RemedialEnrollment).filter_by(remedial_class_id=rem_cls.id, student_id=s1.id).first()
        e2 = db.query(RemedialEnrollment).filter_by(remedial_class_id=rem_cls.id, student_id=s2.id).first()
        e1.attendance_status = "ABSENT"
        e2.attendance_status = "PRESENT"
        db.commit()

        # Upload 2: S2 (still remedial -> must not duplicate & must keep PRESENT), S3 (newly remedial -> auto-enrolled!)
        req2 = ConfirmMarksheetRequest(
            filename="u2.xlsx",
            file_type="excel",
            records=[
                ExtractedRecord(usn="1AB23CS602", name="Overlap S2", subject="DBMS", marks=10.0, max_marks=50.0),
                ExtractedRecord(usn="1AB23CS603", name="New S3", subject="DBMS", marks=14.0, max_marks=50.0),
            ],
            criteria={"DBMS": 20.0},
            max_marks_map={"DBMS": 50.0}
        )
        confirm_marksheet(req=req2, current_teacher=teacher, db=db)

        enrollments = db.query(RemedialEnrollment).filter_by(remedial_class_id=rem_cls.id).all()
        by_usn = {e.student.usn: e.attendance_status for e in enrollments}
        # Exactly 3 enrollments: S1 preserved, S2 preserved without duplication, S3 newly enrolled
        assert len(enrollments) == 3
        assert by_usn == {
            "1AB23CS601": "ABSENT",
            "1AB23CS602": "PRESENT",
            "1AB23CS603": "ENROLLED",
        }
        assert db.query(MarksheetUpload).count() == 2
        assert db.query(RemedialClass).count() == 1
    finally:
        db.close()

def test_student_account_provisioning_login_password_flow_and_reset():
    """
    End-to-end API tests using an isolated in-memory database covering:
    1. New student account provisioning during marksheet confirmation (USN as username, unique temp password, never stored in plaintext).
    2. Existing student account reuse without duplicate creation or password overwrite.
    3. Different students logging in independently and viewing only their own marks, dashboard, and timetable.
    4. Incorrect password rejection on login and password change.
    5. First-login password change enforcement and completion.
    6. Teacher-only password reset issuing a new one-time temporary password.
    """
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from app.core.database import Base, get_db
    from app.core.security import get_password_hash
    from app.models.models import User, Teacher, Student, Subject, RemedialClass

    iso_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    IsoSession = sessionmaker(autocommit=False, autoflush=False, bind=iso_engine)
    Base.metadata.create_all(bind=iso_engine)

    def override_get_db():
        db = IsoSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        db = IsoSession()
        t_user = User(
            username="prov_teacher",
            email="prov@university.edu",
            hashed_password=get_password_hash("TeacherPass!2026"),
            role="TEACHER",
            is_active=True,
            must_change_password=False,
        )
        db.add(t_user)
        db.flush()
        teacher = Teacher(
            user_id=t_user.id,
            name="Prof. Provision",
            department="Computer Science",
            employee_id="EMP_PROV",
        )
        db.add(teacher)
        db.commit()
        teacher_id = teacher.id
        db.close()

        with TestClient(app) as iso_client:
            # Login as teacher
            t_login = iso_client.post(
                "/api/v1/auth/login",
                json={"username": "prov_teacher", "password": "TeacherPass!2026"},
            )
            assert t_login.status_code == 200
            assert t_login.json()["must_change_password"] is False
            t_headers = {"Authorization": f"Bearer {t_login.json()['access_token']}"}

            # 1. Confirm marksheet for newly added students Vivaan Desai and Nisha Kulkarni
            confirm_resp1 = iso_client.post(
                "/api/v1/teacher/confirm-marksheet",
                headers=t_headers,
                json={
                    "filename": "sem5_batch1.xlsx",
                    "file_type": "excel",
                    "records": [
                        {"usn": "1AB23CS021", "name": "Vivaan Desai", "subject": "DBMS", "marks": 14.0, "max_marks": 50.0, "semester": 5},
                        {"usn": "1AB23CS022", "name": "Nisha Kulkarni", "subject": "DBMS", "marks": 42.0, "max_marks": 50.0, "semester": 5},
                    ],
                    "criteria": {"DBMS": 20.0},
                    "max_marks_map": {"DBMS": 50.0},
                    "default_max_marks": 50.0,
                },
            )
            assert confirm_resp1.status_code == 200
            c1 = confirm_resp1.json()
            assert c1["provisioned_accounts_count"] == 2
            creds_by_usn = {c["usn"]: c for c in c1["provisioned_accounts"]}
            assert set(creds_by_usn.keys()) == {"1AB23CS021", "1AB23CS022"}

            vivaan_temp = creds_by_usn["1AB23CS021"]["temporary_password"]
            nisha_temp = creds_by_usn["1AB23CS022"]["temporary_password"]
            assert len(vivaan_temp) >= 12
            assert vivaan_temp != nisha_temp
            assert vivaan_temp != "1ab23cs021@123"

            # Ensure plaintext password is never stored in DB
            db_check = IsoSession()
            try:
                vivaan_user = db_check.query(User).filter(User.username == "1AB23CS021").first()
                assert vivaan_user is not None
                assert vivaan_user.hashed_password != vivaan_temp
                assert vivaan_temp not in vivaan_user.hashed_password
                assert vivaan_user.must_change_password is True
                original_nisha_hash = db_check.query(User).filter(User.username == "1AB23CS022").first().hashed_password

                # Create a published remedial schedule for DBMS
                dbms_sub = db_check.query(Subject).filter(Subject.code == "DBMS").first()
                rem_cls = RemedialClass(
                    subject_id=dbms_sub.id,
                    teacher_id=teacher_id,
                    faculty_name="Prof. Provision",
                    session_date="2026-12-20",
                    start_time="10:00 AM",
                    end_time="11:00 AM",
                    classroom="Room 402",
                    is_published=True,
                )
                db_check.add(rem_cls)
                db_check.commit()
            finally:
                db_check.close()

            # 4. Incorrect password rejection on login
            bad_login = iso_client.post(
                "/api/v1/auth/login",
                json={"username": "1AB23CS021", "password": "WrongPassword1"},
            )
            assert bad_login.status_code == 401

            # 5. First-login enforcement for Vivaan (case-insensitive USN supported)
            vivaan_login = iso_client.post(
                "/api/v1/auth/login",
                json={"username": "1ab23cs021", "password": vivaan_temp},
            )
            assert vivaan_login.status_code == 200
            v_data = vivaan_login.json()
            assert v_data["username"] == "1AB23CS021"
            assert v_data["must_change_password"] is True
            v_headers = {"Authorization": f"Bearer {v_data['access_token']}"}

            # Blocked from dashboard/marks/schedule until password is changed
            assert iso_client.get("/api/v1/student/dashboard", headers=v_headers).status_code == 403
            assert iso_client.get("/api/v1/student/marks", headers=v_headers).status_code == 403
            assert iso_client.get("/api/v1/student/schedule", headers=v_headers).status_code == 403

            # Reject wrong current_password during change-password
            wrong_chg = iso_client.post(
                "/api/v1/auth/change-password",
                headers=v_headers,
                json={"current_password": "NotTheTempPassword1", "new_password": "VivaanNewPass99"},
            )
            assert wrong_chg.status_code == 400

            # Complete first-login password change
            good_chg = iso_client.post(
                "/api/v1/auth/change-password",
                headers=v_headers,
                json={"current_password": vivaan_temp, "new_password": "VivaanNewPass99"},
            )
            assert good_chg.status_code == 200
            assert good_chg.json()["must_change_password"] is False

            # Old temp password rejected; new password succeeds with must_change_password=False
            assert iso_client.post(
                "/api/v1/auth/login",
                json={"username": "1AB23CS021", "password": vivaan_temp},
            ).status_code == 401
            vivaan_login2 = iso_client.post(
                "/api/v1/auth/login",
                json={"username": "1AB23CS021", "password": "VivaanNewPass99"},
            )
            assert vivaan_login2.status_code == 200
            assert vivaan_login2.json()["must_change_password"] is False
            v_headers2 = {"Authorization": f"Bearer {vivaan_login2.json()['access_token']}"}

            # 3. Different students log in independently and see ONLY their own data
            v_dash = iso_client.get("/api/v1/student/dashboard", headers=v_headers2)
            assert v_dash.status_code == 200
            assert v_dash.json()["usn"] == "1AB23CS021"
            assert v_dash.json()["name"] == "Vivaan Desai"
            assert v_dash.json()["remedial_count"] == 1
            v_sched = iso_client.get("/api/v1/student/schedule", headers=v_headers2)
            assert v_sched.status_code == 200
            assert v_sched.json()["status"] == "SCHEDULED"

            # Nisha logs in with her temp password, changes password, and sees ALL_ELIGIBLE
            n_login = iso_client.post(
                "/api/v1/auth/login",
                json={"username": "1AB23CS022", "password": nisha_temp},
            )
            assert n_login.status_code == 200
            n_headers = {"Authorization": f"Bearer {n_login.json()['access_token']}"}
            assert iso_client.post(
                "/api/v1/auth/change-password",
                headers=n_headers,
                json={"current_password": nisha_temp, "new_password": "NishaNewPass88"},
            ).status_code == 200
            n_dash = iso_client.get("/api/v1/student/dashboard", headers=n_headers)
            assert n_dash.status_code == 200
            assert n_dash.json()["usn"] == "1AB23CS022"
            assert n_dash.json()["remedial_count"] == 0
            assert n_dash.json()["is_fully_eligible"] is True
            n_sched = iso_client.get("/api/v1/student/schedule", headers=n_headers)
            assert n_sched.status_code == 200
            assert n_sched.json()["status"] == "ALL_ELIGIBLE"

            # 2. Existing student account reuse on subsequent upload (Vivaan & Nisha preserved, Kabir newly provisioned)
            confirm_resp2 = iso_client.post(
                "/api/v1/teacher/confirm-marksheet",
                headers=t_headers,
                json={
                    "filename": "sem5_batch2.xlsx",
                    "file_type": "excel",
                    "records": [
                        {"usn": "1AB23CS021", "name": "Vivaan Desai", "subject": "DBMS", "marks": 35.0, "max_marks": 50.0, "semester": 5},
                        {"usn": "1AB23CS022", "name": "Nisha Kulkarni", "subject": "DBMS", "marks": 44.0, "max_marks": 50.0, "semester": 5},
                        {"usn": "1AB23CS023", "name": "Kabir Mehta", "subject": "DBMS", "marks": 12.0, "max_marks": 50.0, "semester": 5},
                    ],
                    "criteria": {"DBMS": 20.0},
                    "max_marks_map": {"DBMS": 50.0},
                    "default_max_marks": 50.0,
                },
            )
            assert confirm_resp2.status_code == 200
            c2 = confirm_resp2.json()
            assert c2["provisioned_accounts_count"] == 1
            assert [p["usn"] for p in c2["provisioned_accounts"]] == ["1AB23CS023"]

            # Vivaan's existing password still works and no duplicate students created
            assert iso_client.post(
                "/api/v1/auth/login",
                json={"username": "1AB23CS021", "password": "VivaanNewPass99"},
            ).status_code == 200
            db_verify = IsoSession()
            try:
                assert db_verify.query(Student).filter(Student.usn == "1AB23CS021").count() == 1
                assert db_verify.query(User).filter(User.username == "1AB23CS021").count() == 1
                # Existing password hash for Nisha was NOT overwritten when another marksheet was uploaded
                nisha_u = db_verify.query(User).filter(User.username == "1AB23CS022").first()
                assert nisha_u.hashed_password != original_nisha_hash  # changed by Nisha herself
                assert iso_client.post(
                    "/api/v1/auth/login",
                    json={"username": "1AB23CS022", "password": "NishaNewPass88"},
                ).status_code == 200
                vivaan_student_id = db_verify.query(Student).filter(Student.usn == "1AB23CS021").first().id
            finally:
                db_verify.close()

            # 6. Teacher directory hides hashes & supports one-time password reset
            dir_resp = iso_client.get("/api/v1/teacher/students?semester=5", headers=t_headers)
            assert dir_resp.status_code == 200
            for st_row in dir_resp.json():
                assert "hashed_password" not in st_row
                assert "temporary_password" not in st_row

            # Student cannot call reset-password
            assert iso_client.post(
                f"/api/v1/teacher/students/{vivaan_student_id}/reset-password",
                headers=v_headers2,
            ).status_code == 403

            reset_resp = iso_client.post(
                f"/api/v1/teacher/students/{vivaan_student_id}/reset-password",
                headers=t_headers,
            )
            assert reset_resp.status_code == 200
            reset_data = reset_resp.json()
            reset_temp = reset_data["temporary_password"]
            assert reset_data["usn"] == "1AB23CS021"
            assert reset_data["must_change_password"] is True
            assert reset_temp != "VivaanNewPass99"

            # Old password stops working; new reset password logs in requiring password change
            assert iso_client.post(
                "/api/v1/auth/login",
                json={"username": "1AB23CS021", "password": "VivaanNewPass99"},
            ).status_code == 401
            reset_login = iso_client.post(
                "/api/v1/auth/login",
                json={"username": "1AB23CS021", "password": reset_temp},
            )
            assert reset_login.status_code == 200
            assert reset_login.json()["must_change_password"] is True
    finally:
        app.dependency_overrides.clear()

def test_confirm_marksheet_rolls_back_provisioned_student_accounts_on_failure(monkeypatch):
    """
    7. Verify if an exception happens after student account provisioning during marksheet
    confirmation, newly flushed User and Student rows are rolled back completely.
    """
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.database import Base
    from app.models.models import User, Teacher, Student, MarksheetUpload, MarksheetRecord, StudentMark
    from app.schemas.schemas import ConfirmMarksheetRequest, ExtractedRecord
    from app.api.endpoints.teacher import confirm_marksheet

    test_engine = create_engine("sqlite:///:memory:")
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestSession()

    try:
        t_user = User(username="rb_acct_t", hashed_password="x", role="TEACHER", is_active=True)
        db.add(t_user)
        db.flush()
        teacher = Teacher(user_id=t_user.id, name="Prof Rollback", department="CS", employee_id="EMP_RBA")
        db.add(teacher)
        db.commit()

        # Simulate crash in timetable sync after student users + accounts + marks have been flushed
        def fail_sync(*args, **kwargs):
            raise RuntimeError("Simulated crash after account provisioning")

        monkeypatch.setattr("app.api.endpoints.teacher.TimetableService.sync_enrollments_for_upload", fail_sync)
        req = ConfirmMarksheetRequest(
            filename="fail_prov.xlsx",
            file_type="excel",
            records=[
                ExtractedRecord(usn="1AB23CS099", name="Rollback Student", subject="DBMS", marks=12.0, max_marks=50.0),
            ],
            criteria={"DBMS": 20.0},
            max_marks_map={"DBMS": 50.0},
        )
        with pytest.raises(RuntimeError, match="Simulated crash after account provisioning"):
            confirm_marksheet(req=req, current_teacher=teacher, db=db)

        assert db.query(User).filter(User.username == "1AB23CS099").count() == 0
        assert db.query(Student).filter(Student.usn == "1AB23CS099").count() == 0
        assert db.query(MarksheetUpload).count() == 0
        assert db.query(MarksheetRecord).count() == 0
        assert db.query(StudentMark).count() == 0
    finally:
        db.close()

def test_schema_migration_adds_must_change_password_and_approval_columns():
    """Verify ensure_schema_updates safely adds new columns and preserves legacy users and teachers."""
    from sqlalchemy import create_engine, inspect, text
    from app.core.database import ensure_schema_updates

    legacy_engine = create_engine("sqlite:///:memory:")
    with legacy_engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE users (id INTEGER PRIMARY KEY, username VARCHAR(100) NOT NULL, "
            "hashed_password VARCHAR(255) NOT NULL, role VARCHAR(50) NOT NULL, is_active BOOLEAN)"
        ))
        conn.execute(text(
            "CREATE TABLE teachers (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, "
            "name VARCHAR(150) NOT NULL, department VARCHAR(100) NOT NULL, employee_id VARCHAR(50))"
        ))
        conn.execute(text(
            "INSERT INTO users (id, username, hashed_password, role, is_active) "
            "VALUES (1, 'teacher', 'hashed_pw', 'TEACHER', 1), "
            "(2, 'legacy_student', 'hashed_pw2', 'STUDENT', 1)"
        ))
        conn.execute(text(
            "INSERT INTO teachers (id, user_id, name, department, employee_id) "
            "VALUES (1, 1, 'Legacy Prof', 'CS', 'EMP2024CS01')"
        ))

    ensure_schema_updates(legacy_engine)
    ucols = {c["name"] for c in inspect(legacy_engine).get_columns("users")}
    tcols = {c["name"] for c in inspect(legacy_engine).get_columns("teachers")}
    assert {"must_change_password", "is_admin"}.issubset(ucols)
    assert {"approval_status", "created_at", "reviewed_at", "reviewed_by_user_id"}.issubset(tcols)

    with legacy_engine.connect() as conn:
        t_row = conn.execute(text("SELECT username, must_change_password, is_admin FROM users WHERE id = 1")).fetchone()
        s_row = conn.execute(text("SELECT username, must_change_password, is_admin FROM users WHERE id = 2")).fetchone()
        tr_row = conn.execute(text("SELECT approval_status FROM teachers WHERE id = 1")).fetchone()
        assert t_row[0] == "teacher" and t_row[1] in (0, False) and t_row[2] in (1, True)
        assert s_row[0] == "legacy_student" and s_row[1] in (0, False) and s_row[2] in (0, False)
        assert tr_row[0] == "APPROVED"


def _make_isolated_db():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from app.core.database import Base

    iso_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    IsoSession = sessionmaker(autocommit=False, autoflush=False, bind=iso_engine)
    Base.metadata.create_all(bind=iso_engine)
    return IsoSession


def test_student_self_registration_and_activation_flows():
    """
    Tests 1-10, 19, 20:
    - Student registration with valid unlinked USN + matching name succeeds & links existing Student record.
    - Unknown USN rejected with exact message; mismatched name rejected.
    - Duplicate USN & duplicate email rejected; role escalation rejected; plaintext never stored.
    - Existing auto-provisioned student (must_change_password=True) requires temporary password activation,
      reuses single User+Student without duplication, and never overwrites established passwords.
    - Student logs in via USN or email and accesses ONLY their own records.
    """
    from app.core.database import get_db
    from app.core.security import get_password_hash
    from app.models.models import User, Teacher, Student, Subject, StudentMark

    IsoSession = _make_isolated_db()

    def override_get_db():
        db = IsoSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        db = IsoSession()
        t_user = User(
            username="admin_t",
            email="admin_t@university.edu",
            hashed_password=get_password_hash("AdminPass!2026"),
            role="TEACHER",
            is_active=True,
            is_admin=True,
            must_change_password=False,
        )
        db.add(t_user)
        db.flush()
        teacher = Teacher(
            user_id=t_user.id,
            name="Admin Prof",
            department="CS",
            employee_id="EMP_ADM1",
            approval_status="APPROVED",
        )
        db.add(teacher)

        sub = Subject(code="DBMS", name="DBMS", department="CS", semester=5)
        db.add(sub)
        db.flush()

        # Pre-existing student record with NO User linked yet (simulates pre-provisioned roster row)
        unlinked_student = Student(
            user_id=None,
            usn="1AB23CS050",
            name="Asha Verma",
            department="Computer Science",
            semester=5,
        )
        db.add(unlinked_student)
        db.flush()
        db.add(StudentMark(
            student_id=unlinked_student.id,
            subject_id=sub.id,
            marks_obtained=15.0,
            max_marks=50.0,
            status="REMEDIAL REQUIRED",
        ))

        # Pre-existing student who already has an active established account (must_change_password=False)
        est_user = User(
            username="1AB23CS051",
            email="established@university.edu",
            hashed_password=get_password_hash("EstablishedPass1"),
            role="STUDENT",
            is_active=True,
            is_admin=False,
            must_change_password=False,
        )
        db.add(est_user)
        db.flush()
        est_student = Student(
            user_id=est_user.id,
            usn="1AB23CS051",
            name="Karan Rao",
            department="Computer Science",
            semester=5,
            email=est_user.email,
        )
        db.add(est_student)
        db.commit()
        db.close()

        with TestClient(app) as c:
            # 2. Unknown USN rejected with exact message
            r_unknown = c.post("/api/v1/auth/register/student", json={
                "name": "Ghost Student",
                "usn": "1AB23CS999",
                "email": "ghost@university.edu",
                "password": "ValidPass123",
                "confirm_password": "ValidPass123",
            })
            assert r_unknown.status_code == 404
            assert r_unknown.json()["detail"] == "Your student record was not found. Please contact your teacher or administrator."

            # 3. Mismatched name rejected
            r_mismatch = c.post("/api/v1/auth/register/student", json={
                "name": "Wrong Identity",
                "usn": "1AB23CS050",
                "email": "asha@university.edu",
                "password": "ValidPass123",
                "confirm_password": "ValidPass123",
            })
            assert r_mismatch.status_code == 400

            # 20. Role escalation rejected on student sign up
            r_esc = c.post("/api/v1/auth/register/student", json={
                "name": "Asha Verma",
                "usn": "1AB23CS050",
                "email": "asha@university.edu",
                "password": "ValidPass123",
                "confirm_password": "ValidPass123",
                "role": "ADMIN",
                "is_admin": True,
            })
            assert r_esc.status_code == 403

            # 5. Duplicate email rejected
            r_dup_email = c.post("/api/v1/auth/register/student", json={
                "name": "Asha Verma",
                "usn": "1AB23CS050",
                "email": "established@university.edu",
                "password": "ValidPass123",
                "confirm_password": "ValidPass123",
            })
            assert r_dup_email.status_code == 400

            # 1. Valid student registration links ONE User to the existing Student record
            r_ok = c.post("/api/v1/auth/register/student", json={
                "name": "  asha   verma ",
                "usn": "1ab23cs050",
                "email": "Asha.Verma@university.edu",
                "password": "AshaStrong123",
                "confirm_password": "AshaStrong123",
            })
            assert r_ok.status_code == 201
            assert r_ok.json()["usn"] == "1AB23CS050"

            # 4 & 9. Duplicate USN rejected & existing established password NOT overwritten
            r_dup_usn = c.post("/api/v1/auth/register/student", json={
                "name": "Asha Verma",
                "usn": "1AB23CS050",
                "email": "asha2@university.edu",
                "password": "NewAttemptPass1",
                "confirm_password": "NewAttemptPass1",
            })
            assert r_dup_usn.status_code == 409

            r_overwrite = c.post("/api/v1/auth/register/student", json={
                "name": "Karan Rao",
                "usn": "1AB23CS051",
                "email": "karan@university.edu",
                "password": "AttackerPass1",
                "confirm_password": "AttackerPass1",
            })
            assert r_overwrite.status_code == 409
            assert c.post("/api/v1/auth/login", json={"username": "1AB23CS051", "password": "EstablishedPass1"}).status_code == 200
            assert c.post("/api/v1/auth/login", json={"username": "1AB23CS051", "password": "AttackerPass1"}).status_code == 401

            # 6 & 7. Login via USN and via email + 10. Student sees ONLY own records + 19. Not plaintext
            db_c = IsoSession()
            try:
                assert db_c.query(Student).filter(Student.usn == "1AB23CS050").count() == 1
                assert db_c.query(User).filter(User.username == "1AB23CS050").count() == 1
                asha_user = db_c.query(User).filter(User.username == "1AB23CS050").first()
                assert asha_user.hashed_password != "AshaStrong123"
                assert "AshaStrong123" not in asha_user.hashed_password
            finally:
                db_c.close()

            l_usn = c.post("/api/v1/auth/login", json={"username": "1AB23CS050", "password": "AshaStrong123"})
            l_email = c.post("/api/v1/auth/login", json={"username": "asha.verma@university.edu", "password": "AshaStrong123"})
            assert l_usn.status_code == 200 and l_email.status_code == 200
            asha_headers = {"Authorization": f"Bearer {l_email.json()['access_token']}"}
            dash = c.get("/api/v1/student/dashboard", headers=asha_headers)
            assert dash.status_code == 200
            assert dash.json()["usn"] == "1AB23CS050"
            assert c.get("/api/v1/teacher/dashboard", headers=asha_headers).status_code == 403

            # 8. Auto-provisioned account via marksheet confirm activated safely using temp password
            t_tok = c.post("/api/v1/auth/login", json={"username": "admin_t", "password": "AdminPass!2026"}).json()["access_token"]
            t_headers = {"Authorization": f"Bearer {t_tok}"}
            conf = c.post("/api/v1/teacher/confirm-marksheet", headers=t_headers, json={
                "filename": "prov_act.xlsx",
                "file_type": "excel",
                "records": [
                    {"usn": "1AB23CS052", "name": "Dev Patel", "subject": "DBMS", "marks": 35.0, "max_marks": 50.0, "semester": 5}
                ],
                "criteria": {"DBMS": 20.0},
                "max_marks_map": {"DBMS": 50.0},
                "default_max_marks": 50.0,
            })
            assert conf.status_code == 200
            temp_pwd = conf.json()["provisioned_accounts"][0]["temporary_password"]

            # Without temporary password returns 409 ACTIVATION_REQUIRED
            need_act = c.post("/api/v1/auth/register/student", json={
                "name": "Dev Patel",
                "usn": "1AB23CS052",
                "email": "dev.patel@university.edu",
                "password": "DevNewPass123",
                "confirm_password": "DevNewPass123",
            })
            assert need_act.status_code == 409
            assert need_act.json()["code"] == "ACTIVATION_REQUIRED"

            # Wrong temporary password rejected
            bad_act = c.post("/api/v1/auth/activate-student", json={
                "name": "Dev Patel",
                "usn": "1AB23CS052",
                "email": "dev.patel@university.edu",
                "temporary_password": "WrongTempPassword1",
                "password": "DevNewPass123",
                "confirm_password": "DevNewPass123",
            })
            assert bad_act.status_code == 400

            # Correct temporary password activates existing single account safely
            ok_act = c.post("/api/v1/auth/activate-student", json={
                "name": "Dev Patel",
                "usn": "1AB23CS052",
                "email": "dev.patel@university.edu",
                "temporary_password": temp_pwd,
                "password": "DevNewPass123",
                "confirm_password": "DevNewPass123",
            })
            assert ok_act.status_code == 200
            assert ok_act.json()["activated"] is True

            db_c2 = IsoSession()
            try:
                assert db_c2.query(Student).filter(Student.usn == "1AB23CS052").count() == 1
                assert db_c2.query(User).filter(User.username == "1AB23CS052").count() == 1
            finally:
                db_c2.close()

            dev_login = c.post("/api/v1/auth/login", json={"username": "dev.patel@university.edu", "password": "DevNewPass123"})
            assert dev_login.status_code == 200
            assert dev_login.json()["must_change_password"] is False
            dev_headers = {"Authorization": f"Bearer {dev_login.json()['access_token']}"}
            dev_dash = c.get("/api/v1/student/dashboard", headers=dev_headers)
            assert dev_dash.status_code == 200
            assert dev_dash.json()["usn"] == "1AB23CS052"
            assert dev_dash.json()["is_fully_eligible"] is True
    finally:
        app.dependency_overrides.clear()


def test_teacher_self_registration_and_admin_approval():
    """
    Tests 11-20:
    - Teacher registration creates a PENDING non-admin account, rejects duplicate employee_id/email and role escalation.
    - Pending teacher cannot sign in or access teacher dashboard.
    - Non-admin (student or approved non-admin teacher) cannot list/approve/reject registrations.
    - Admin can view pending registrations, approve one (then teacher can sign in), and reject another (rejected teacher stays blocked).
    """
    from app.core.database import get_db
    from app.core.security import get_password_hash
    from app.models.models import User, Teacher

    IsoSession = _make_isolated_db()

    def override_get_db():
        db = IsoSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        db = IsoSession()
        admin_user = User(
            username="sys_admin",
            email="sysadmin@university.edu",
            hashed_password=get_password_hash("AdminRoot!2026"),
            role="TEACHER",
            is_active=True,
            is_admin=True,
            must_change_password=False,
        )
        db.add(admin_user)
        db.flush()
        db.add(Teacher(
            user_id=admin_user.id,
            name="System Admin",
            department="Administration",
            employee_id="EMP_ROOT1",
            approval_status="APPROVED",
        ))
        db.commit()
        db.close()

        with TestClient(app) as c:
            # 20. Role escalation rejected
            esc_resp = c.post("/api/v1/auth/register/teacher", json={
                "name": "Evil Teacher",
                "employee_id": "EMP_EVIL",
                "email": "evil@university.edu",
                "department": "CS",
                "password": "Password123",
                "confirm_password": "Password123",
                "role": "ADMIN",
                "is_admin": True,
            })
            assert esc_resp.status_code == 403

            # 11. Teacher registration creates PENDING account
            reg1 = c.post("/api/v1/auth/register/teacher", json={
                "name": "Prof. Ananya Iyer",
                "employee_id": "EMP2026CS10",
                "email": "ananya@university.edu",
                "department": "Computer Science",
                "password": "AnanyaPass123",
                "confirm_password": "AnanyaPass123",
            })
            assert reg1.status_code == 201
            reg1_data = reg1.json()
            assert reg1_data["approval_status"] == "PENDING"

            # Second teacher for rejection test
            reg2 = c.post("/api/v1/auth/register/teacher", json={
                "name": "Prof. Rejected User",
                "employee_id": "EMP2026CS11",
                "email": "rejected@university.edu",
                "department": "Mathematics",
                "password": "RejectPass123",
                "confirm_password": "RejectPass123",
            })
            assert reg2.status_code == 201
            reg2_id = reg2.json()["teacher_id"]

            # 12 & 13. Duplicate employee ID and duplicate email rejected
            dup_emp = c.post("/api/v1/auth/register/teacher", json={
                "name": "Dup Emp",
                "employee_id": "emp2026cs10",
                "email": "unique@university.edu",
                "department": "CS",
                "password": "Password123",
                "confirm_password": "Password123",
            })
            assert dup_emp.status_code == 400

            dup_mail = c.post("/api/v1/auth/register/teacher", json={
                "name": "Dup Mail",
                "employee_id": "EMP2026CS99",
                "email": "ANANYA@university.edu",
                "department": "CS",
                "password": "Password123",
                "confirm_password": "Password123",
            })
            assert dup_mail.status_code == 400

            # 14. Pending teacher cannot sign in
            pending_login = c.post("/api/v1/auth/login", json={
                "username": "ananya@university.edu",
                "password": "AnanyaPass123",
            })
            assert pending_login.status_code == 403
            assert "pending" in pending_login.json()["detail"].lower()

            # Ensure password not stored in plaintext & is_admin=False
            db_check = IsoSession()
            try:
                u_ananya = db_check.query(User).filter(User.email == "ananya@university.edu").first()
                assert u_ananya.hashed_password != "AnanyaPass123"
                assert u_ananya.is_admin is False
            finally:
                db_check.close()

            # Admin logs in and views pending queue
            admin_login = c.post("/api/v1/auth/login", json={
                "username": "sys_admin",
                "password": "AdminRoot!2026",
            })
            assert admin_login.status_code == 200
            assert admin_login.json()["is_admin"] is True
            a_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

            pending_list = c.get("/api/v1/admin/teacher-registrations?status=PENDING", headers=a_headers)
            assert pending_list.status_code == 200
            pending_emails = {r["email"] for r in pending_list.json()}
            assert {"ananya@university.edu", "rejected@university.edu"}.issubset(pending_emails)

            # 16. Admin approves Ananya, rejects reg2
            t1_id = reg1_data["teacher_id"]
            app_resp = c.post(f"/api/v1/admin/teacher-registrations/{t1_id}/approve", headers=a_headers)
            assert app_resp.status_code == 200
            assert app_resp.json()["approval_status"] == "APPROVED"

            rej_resp = c.post(f"/api/v1/admin/teacher-registrations/{reg2_id}/reject", headers=a_headers)
            assert rej_resp.status_code == 200
            assert rej_resp.json()["approval_status"] == "REJECTED"

            # 17. Approved teacher can sign in and access teacher dashboard
            ananya_login = c.post("/api/v1/auth/login", json={
                "username": "EMP2026CS10",
                "password": "AnanyaPass123",
            })
            assert ananya_login.status_code == 200
            assert ananya_login.json()["is_admin"] is False
            t_headers = {"Authorization": f"Bearer {ananya_login.json()['access_token']}"}
            assert c.get("/api/v1/teacher/dashboard?semester=5", headers=t_headers).status_code == 200

            # 15. Non-admin approved teacher CANNOT approve/list/reject registrations
            assert c.get("/api/v1/admin/teacher-registrations", headers=t_headers).status_code == 403
            assert c.post(f"/api/v1/admin/teacher-registrations/{reg2_id}/approve", headers=t_headers).status_code == 403

            # 18. Rejected teacher cannot sign in
            rej_login = c.post("/api/v1/auth/login", json={
                "username": "rejected@university.edu",
                "password": "RejectPass123",
            })
            assert rej_login.status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_forgot_password_and_single_use_expiring_token_reset(monkeypatch):
    """
    Test 21:
    - When SMTP is unconfigured, forgot-password reports honest config instructions without pretending email was sent or returning raw tokens.
    - When SMTP is configured (mocked), forgot-password sends an expiring single-use reset link,
      stores only a SHA-256 hash in DB, rejects expired/invalid/reused tokens, and updates the password cleanly.
    """
    from datetime import datetime, timedelta
    import re as py_re
    from app.core.config import settings
    from app.core.database import get_db
    from app.core.security import get_password_hash, hash_reset_token
    from app.models.models import User, PasswordResetToken

    IsoSession = _make_isolated_db()

    def override_get_db():
        db = IsoSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        db = IsoSession()
        u = User(
            username="1AB23CS088",
            email="reset.student@university.edu",
            hashed_password=get_password_hash("OldPassword123"),
            role="STUDENT",
            is_active=True,
            is_admin=False,
            must_change_password=False,
        )
        db.add(u)
        db.commit()
        user_id = u.id
        db.close()

        with TestClient(app) as c:
            # 1. Without SMTP configured -> reports honestly & reveals no token
            monkeypatch.setattr(settings, "SMTP_HOST", None)
            monkeypatch.setattr(settings, "SMTP_USER", None)
            monkeypatch.setattr(settings, "SMTP_PASSWORD", None)
            monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", None)

            no_smtp = c.post("/api/v1/auth/forgot-password", json={"identifier": "1AB23CS088"})
            assert no_smtp.status_code == 200
            ns_data = no_smtp.json()
            assert ns_data["email_configured"] is False
            assert ns_data["email_sent"] is False
            assert "SMTP_HOST" in ns_data["required_config"]
            assert "token" not in ns_data

            # 2. With SMTP configured -> stores hashed token, emails link, enforces expiry & single use
            sent_messages = []

            class FakeSMTP:
                def __init__(self, host, port, timeout=15):
                    pass

                def __enter__(self):
                    return self

                def __exit__(self, exc_type, exc, tb):
                    return False

                def starttls(self):
                    pass

                def login(self, user, password):
                    pass

                def send_message(self, msg):
                    sent_messages.append({"to": msg["To"], "body": msg.get_content()})

            monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.edu")
            monkeypatch.setattr(settings, "SMTP_PORT", 587)
            monkeypatch.setattr(settings, "SMTP_USER", "noreply@example.edu")
            monkeypatch.setattr(settings, "SMTP_PASSWORD", "secret")
            monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "noreply@example.edu")
            monkeypatch.setattr("app.api.endpoints.auth.smtplib.SMTP", FakeSMTP)

            with_smtp = c.post("/api/v1/auth/forgot-password", json={"identifier": "reset.student@university.edu"})
            assert with_smtp.status_code == 200
            ws_data = with_smtp.json()
            assert ws_data["email_configured"] is True
            assert ws_data["email_sent"] is True
            assert len(sent_messages) == 1
            assert sent_messages[0]["to"] == "reset.student@university.edu"

            m = py_re.search(r"token=([^\s]+)", sent_messages[0]["body"])
            assert m is not None
            raw_token = m.group(1)

            # Verify DB stores only SHA-256 hash, never raw token
            db_check = IsoSession()
            try:
                t_row = db_check.query(PasswordResetToken).filter(PasswordResetToken.user_id == user_id).first()
                assert t_row is not None
                assert t_row.token_hash != raw_token
                assert t_row.token_hash == hash_reset_token(raw_token)
            finally:
                db_check.close()

            # Invalid token rejected
            bad_tok = c.post("/api/v1/auth/reset-password", json={
                "token": "completely-invalid-token-12345",
                "new_password": "BrandNewPassword1",
                "confirm_password": "BrandNewPassword1",
            })
            assert bad_tok.status_code == 400

            # Valid token succeeds once
            ok_reset = c.post("/api/v1/auth/reset-password", json={
                "token": raw_token,
                "new_password": "BrandNewPassword1",
                "confirm_password": "BrandNewPassword1",
            })
            assert ok_reset.status_code == 200

            # Reusing already consumed token rejected
            reuse_reset = c.post("/api/v1/auth/reset-password", json={
                "token": raw_token,
                "new_password": "AnotherPassword2",
                "confirm_password": "AnotherPassword2",
            })
            assert reuse_reset.status_code == 400

            # Old password rejected, new password succeeds
            assert c.post("/api/v1/auth/login", json={"username": "1AB23CS088", "password": "OldPassword123"}).status_code == 401
            assert c.post("/api/v1/auth/login", json={"username": "1AB23CS088", "password": "BrandNewPassword1"}).status_code == 200

            # Expired token rejected
            db_exp = IsoSession()
            try:
                exp_raw = "expired_test_token_value_123456"
                db_exp.add(PasswordResetToken(
                    user_id=user_id,
                    token_hash=hash_reset_token(exp_raw),
                    expires_at=datetime.utcnow() - timedelta(minutes=5),
                ))
                db_exp.commit()
            finally:
                db_exp.close()

            exp_resp = c.post("/api/v1/auth/reset-password", json={
                "token": "expired_test_token_value_123456",
                "new_password": "ExpiredAttempt1",
                "confirm_password": "ExpiredAttempt1",
            })
            assert exp_resp.status_code == 400
    finally:
        app.dependency_overrides.clear()


def test_admin_teacher_monitoring_and_record_isolation():
    """
    Verify:
    - Admin sees all approved teachers (excluding pending/rejected) and can view individual
      teacher dashboards (details, subjects, students, uploads, remedial lists, timetables)
      without impersonation or teacher passwords.
    - Regular teachers are restricted to their own uploads, subjects, classes, and students.
    - Students cannot access admin or teacher endpoints.
    """
    from app.core.database import get_db
    from app.core.security import get_password_hash
    from app.models.models import User, Teacher, Student

    IsoSession = _make_isolated_db()

    def override_get_db():
        db = IsoSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        db = IsoSession()
        admin_u = User(
            username="mon_admin",
            email="mon_admin@university.edu",
            hashed_password=get_password_hash("AdminMon!2026"),
            role="TEACHER",
            is_active=True,
            is_admin=True,
        )
        t1_u = User(
            username="t1@university.edu",
            email="t1@university.edu",
            hashed_password=get_password_hash("TeacherOne!2026"),
            role="TEACHER",
            is_active=True,
            is_admin=False,
        )
        t2_u = User(
            username="t2@university.edu",
            email="t2@university.edu",
            hashed_password=get_password_hash("TeacherTwo!2026"),
            role="TEACHER",
            is_active=True,
            is_admin=False,
        )
        tp_u = User(
            username="tp@university.edu",
            email="tp@university.edu",
            hashed_password=get_password_hash("TeacherPend!2026"),
            role="TEACHER",
            is_active=True,
            is_admin=False,
        )
        db.add_all([admin_u, t1_u, t2_u, tp_u])
        db.flush()

        db.add(Teacher(user_id=admin_u.id, name="Admin Root", department="Admin", employee_id="EMP_MON_ADM", approval_status="APPROVED"))
        t1 = Teacher(user_id=t1_u.id, name="Prof. Alpha", department="CS", employee_id="EMP_MON_1", approval_status="APPROVED")
        t2 = Teacher(user_id=t2_u.id, name="Prof. Beta", department="IT", employee_id="EMP_MON_2", approval_status="APPROVED")
        db.add_all([t1, t2, Teacher(user_id=tp_u.id, name="Prof. Pending", department="EC", employee_id="EMP_MON_P", approval_status="PENDING")])
        db.commit()
        t1_id, t2_id = t1.id, t2.id
        db.close()

        with TestClient(app) as c:
            adm_h = {"Authorization": f"Bearer {c.post('/api/v1/auth/login', json={'username': 'mon_admin', 'password': 'AdminMon!2026'}).json()['access_token']}"}
            t1_h = {"Authorization": f"Bearer {c.post('/api/v1/auth/login', json={'username': 't1@university.edu', 'password': 'TeacherOne!2026'}).json()['access_token']}"}
            t2_h = {"Authorization": f"Bearer {c.post('/api/v1/auth/login', json={'username': 't2@university.edu', 'password': 'TeacherTwo!2026'}).json()['access_token']}"}

            # Teacher 1 uploads DBMS
            up1 = c.post("/api/v1/teacher/confirm-marksheet", headers=t1_h, json={
                "filename": "alpha_dbms.xlsx",
                "file_type": "excel",
                "records": [
                    {"usn": "1AB23CS301", "name": "Stu One", "subject": "DBMS", "marks": 12.0, "max_marks": 50.0, "semester": 5},
                    {"usn": "1AB23CS302", "name": "Stu Two", "subject": "DBMS", "marks": 42.0, "max_marks": 50.0, "semester": 5},
                ],
                "criteria": {"DBMS": 20.0},
                "max_marks_map": {"DBMS": 50.0},
            })
            assert up1.status_code == 200
            s1_temp = up1.json()["provisioned_accounts"][0]["temporary_password"]

            # Teacher 2 uploads OS
            up2 = c.post("/api/v1/teacher/confirm-marksheet", headers=t2_h, json={
                "filename": "beta_os.xlsx",
                "file_type": "excel",
                "records": [
                    {"usn": "1AB23CS303", "name": "Stu Three", "subject": "OS", "marks": 15.0, "max_marks": 50.0, "semester": 5},
                ],
                "criteria": {"OS": 20.0},
                "max_marks_map": {"OS": 50.0},
            })
            assert up2.status_code == 200

            # Admin lists approved teachers only (Pending excluded)
            t_list = c.get("/api/v1/admin/teachers?semester=5", headers=adm_h)
            assert t_list.status_code == 200
            by_name = {item["name"]: item for item in t_list.json()}
            assert "Prof. Alpha" in by_name
            assert "Prof. Beta" in by_name
            assert "Prof. Pending" not in by_name
            assert by_name["Prof. Alpha"]["assigned_subjects"] == ["DBMS"]
            assert by_name["Prof. Beta"]["assigned_subjects"] == ["OS"]

            # Admin opens Teacher 1 monitoring dashboard cleanly without teacher password
            d1 = c.get(f"/api/v1/admin/teachers/{t1_id}/dashboard?semester=5", headers=adm_h)
            assert d1.status_code == 200
            d1_json = d1.json()
            assert d1_json["teacher"]["name"] == "Prof. Alpha"
            assert [s["code"] for s in d1_json["assigned_subjects"]] == ["DBMS"]
            assert [st["usn"] for st in d1_json["students"]] == ["1AB23CS301", "1AB23CS302"]
            assert [u["filename"] for u in d1_json["uploaded_marksheets"]] == ["alpha_dbms.xlsx"]
            assert d1_json["remedial_lists"][0]["students"][0]["usn"] == "1AB23CS301"

            # Admin opens Teacher 2 monitoring dashboard
            d2 = c.get(f"/api/v1/admin/teachers/{t2_id}/dashboard?semester=5", headers=adm_h)
            assert d2.status_code == 200
            assert [s["code"] for s in d2.json()["assigned_subjects"]] == ["OS"]
            assert [st["usn"] for st in d2.json()["students"]] == ["1AB23CS303"]

            # Teacher 1 sees ONLY Teacher 1's own records and cannot touch admin endpoints or Teacher 2's student
            t1_students = c.get("/api/v1/teacher/students?semester=5", headers=t1_h).json()
            assert [s["usn"] for s in t1_students] == ["1AB23CS301", "1AB23CS302"]
            assert c.get("/api/v1/admin/teachers", headers=t1_h).status_code == 403
            assert c.get("/api/v1/admin/remedial-list", headers=t1_h).status_code == 403
            assert c.get("/api/v1/admin/timetable", headers=t1_h).status_code == 403

            db_s3 = IsoSession()
            try:
                stu3_id = db_s3.query(Student).filter(Student.usn == "1AB23CS303").first().id
            finally:
                db_s3.close()
            assert c.post(f"/api/v1/teacher/students/{stu3_id}/reset-password", headers=t1_h).status_code == 403

            # Student cannot access admin endpoints
            s1_tok = c.post("/api/v1/auth/login", json={"username": "1AB23CS301", "password": s1_temp}).json()["access_token"]
            s1_h = {"Authorization": f"Bearer {s1_tok}"}
            c.post("/api/v1/auth/change-password", headers=s1_h, json={"current_password": s1_temp, "new_password": "StuNewPass123"})
            s1_h2 = {"Authorization": f"Bearer {c.post('/api/v1/auth/login', json={'username': '1AB23CS301', 'password': 'StuNewPass123'}).json()['access_token']}"}
            assert c.get("/api/v1/admin/teachers", headers=s1_h2).status_code == 403
            assert c.get("/api/v1/admin/remedial-list", headers=s1_h2).status_code == 403
            assert c.get("/api/v1/teacher/dashboard", headers=s1_h2).status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_consolidated_university_remedial_list_filters_and_excel_export():
    """
    Verify:
    - Combines active remedial records from every teacher.
    - Preserves multiple remedial subjects per student while separating unique_student_count
      and total_remedial_assignments.
    - Supports filtering by faculty, subject, student, date, and search keyword.
    - Exports a valid filtered Excel workbook.
    """
    import io
    import pandas as pd
    from app.core.database import get_db
    from app.core.security import get_password_hash
    from app.models.models import User, Teacher, Subject

    IsoSession = _make_isolated_db()

    def override_get_db():
        db = IsoSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        db = IsoSession()
        adm_u = User(username="cons_adm", email="cons_adm@u.edu", hashed_password=get_password_hash("AdminCon!2026"), role="TEACHER", is_active=True, is_admin=True)
        t1_u = User(username="cons_t1@u.edu", email="cons_t1@u.edu", hashed_password=get_password_hash("Teach1!2026"), role="TEACHER", is_active=True, is_admin=False)
        t2_u = User(username="cons_t2@u.edu", email="cons_t2@u.edu", hashed_password=get_password_hash("Teach2!2026"), role="TEACHER", is_active=True, is_admin=False)
        db.add_all([adm_u, t1_u, t2_u])
        db.flush()
        db.add(Teacher(user_id=adm_u.id, name="Admin Con", department="Admin", employee_id="EMP_CON_A", approval_status="APPROVED"))
        t1 = Teacher(user_id=t1_u.id, name="Prof. Priya", department="CS", employee_id="EMP_CON_1", approval_status="APPROVED")
        t2 = Teacher(user_id=t2_u.id, name="Prof. Arjun", department="CS", employee_id="EMP_CON_2", approval_status="APPROVED")
        db.add_all([t1, t2])
        db.commit()
        t1_id, t2_id = t1.id, t2.id
        db.close()

        with TestClient(app) as c:
            adm_h = {"Authorization": f"Bearer {c.post('/api/v1/auth/login', json={'username': 'cons_adm', 'password': 'AdminCon!2026'}).json()['access_token']}"}
            t1_h = {"Authorization": f"Bearer {c.post('/api/v1/auth/login', json={'username': 'cons_t1@u.edu', 'password': 'Teach1!2026'}).json()['access_token']}"}
            t2_h = {"Authorization": f"Bearer {c.post('/api/v1/auth/login', json={'username': 'cons_t2@u.edu', 'password': 'Teach2!2026'}).json()['access_token']}"}

            # Teacher 1 uploads DBMS: S1 fails (10/50), S2 fails (14/50), S3 passes (40/50)
            c.post("/api/v1/teacher/confirm-marksheet", headers=t1_h, json={
                "filename": "dbms.xlsx",
                "file_type": "excel",
                "records": [
                    {"usn": "1AB23CS401", "name": "Rhea Nair", "subject": "DBMS", "marks": 10.0, "max_marks": 50.0, "semester": 5},
                    {"usn": "1AB23CS402", "name": "Vikram Joshi", "subject": "DBMS", "marks": 14.0, "max_marks": 50.0, "semester": 5},
                    {"usn": "1AB23CS403", "name": "Meera Rao", "subject": "DBMS", "marks": 40.0, "max_marks": 50.0, "semester": 5},
                ],
                "criteria": {"DBMS": 20.0},
                "max_marks_map": {"DBMS": 50.0},
            })

            # Teacher 2 uploads CN: S1 fails again (12/50), S2 passes (35/50)
            c.post("/api/v1/teacher/confirm-marksheet", headers=t2_h, json={
                "filename": "cn.xlsx",
                "file_type": "excel",
                "records": [
                    {"usn": "1AB23CS401", "name": "Rhea Nair", "subject": "CN", "marks": 12.0, "max_marks": 50.0, "semester": 5},
                    {"usn": "1AB23CS402", "name": "Vikram Joshi", "subject": "CN", "marks": 35.0, "max_marks": 50.0, "semester": 5},
                ],
                "criteria": {"CN": 20.0},
                "max_marks_map": {"CN": 50.0},
            })

            db_s = IsoSession()
            try:
                dbms_id = db_s.query(Subject).filter(Subject.code == "DBMS").first().id
                cn_id = db_s.query(Subject).filter(Subject.code == "CN").first().id
            finally:
                db_s.close()

            # Verify unassigned remedial row displays "Not Assigned" BEFORE any timetable exists
            pre_res = c.get("/api/v1/admin/remedial-list?semester=5", headers=adm_h)
            assert pre_res.status_code == 200
            pre_rec = pre_res.json()["records"][0]
            assert pre_rec["faculty_name"] == "Not Assigned"
            assert pre_rec["session_date"] is None
            assert pre_rec["session_day"] == "Not Assigned"
            assert pre_rec["start_time"] == "Not Assigned"
            assert pre_rec["end_time"] == "Not Assigned"
            assert pre_rec["room_number"] == "Not Assigned"

            # Schedule non-overlapping classes for DBMS (Saturday 2026-12-12) and CN (Sunday 2026-12-13)
            assert c.post("/api/v1/admin/timetable", headers=adm_h, json={
                "subject_id": dbms_id, "teacher_id": t1_id, "faculty_name": "Prof. Priya",
                "session_date": "2026-12-12", "start_time": "10:00 AM", "end_time": "11:00 AM",
                "classroom": "Room 101", "is_published": True,
            }).status_code == 200
            assert c.post("/api/v1/admin/timetable", headers=adm_h, json={
                "subject_id": cn_id, "teacher_id": t2_id, "faculty_name": "Prof. Arjun",
                "session_date": "2026-12-13", "start_time": "02:00 PM", "end_time": "03:00 PM",
                "classroom": "Room 102", "is_published": True,
            }).status_code == 200

            # Unfiltered consolidated view: 2 unique students (Rhea, Vikram), 3 total remedial assignments
            all_res = c.get("/api/v1/admin/remedial-list?semester=5", headers=adm_h)
            assert all_res.status_code == 200
            data = all_res.json()
            assert data["unique_student_count"] == 2
            assert data["total_remedial_assignments"] == 3
            pairs = {
                (r["usn"], r["subject_code"]): (
                    r["faculty_name"], r["session_date"], r["session_day"],
                    r["start_time"], r["end_time"], r["room_number"]
                )
                for r in data["records"]
            }
            assert pairs[("1AB23CS401", "DBMS")] == ("Prof. Priya", "2026-12-12", "Saturday", "10:00 AM", "11:00 AM", "Room 101")
            assert pairs[("1AB23CS401", "CN")] == ("Prof. Arjun", "2026-12-13", "Sunday", "02:00 PM", "03:00 PM", "Room 102")
            assert pairs[("1AB23CS402", "DBMS")][0] == "Prof. Priya"

            # Filters
            by_fac = c.get("/api/v1/admin/remedial-list?semester=5&faculty=Arjun", headers=adm_h).json()
            assert by_fac["unique_student_count"] == 1 and by_fac["total_remedial_assignments"] == 1
            assert by_fac["records"][0]["subject_code"] == "CN"

            by_sub = c.get("/api/v1/admin/remedial-list?semester=5&subject=DBMS", headers=adm_h).json()
            assert by_sub["unique_student_count"] == 2 and by_sub["total_remedial_assignments"] == 2

            by_stu = c.get("/api/v1/admin/remedial-list?semester=5&student=Rhea", headers=adm_h).json()
            assert by_stu["unique_student_count"] == 1 and by_stu["total_remedial_assignments"] == 2

            by_date = c.get("/api/v1/admin/remedial-list?semester=5&date=2026-12-13", headers=adm_h).json()
            assert by_date["total_remedial_assignments"] == 1

            # Excel export includes all 9 required columns with real timetable metadata
            xl = c.get("/api/v1/admin/remedial-list/export/excel?semester=5", headers=adm_h)
            assert xl.status_code == 200
            df_sum = pd.read_excel(io.BytesIO(xl.content), sheet_name="Summary")
            df_list = pd.read_excel(io.BytesIO(xl.content), sheet_name="University Remedial List")
            assert int(df_sum["Unique Remedial Students"].iloc[0]) == 2
            assert int(df_sum["Total Subject-Wise Assignments"].iloc[0]) == 3
            assert len(df_list) == 3
            required_cols = [
                "Student Name",
                "USN",
                "Subject",
                "Assigned Teacher / Faculty Name",
                "Remedial Date",
                "Day",
                "Start Time",
                "End Time",
                "Room Number",
            ]
            for col in required_cols:
                assert col in df_list.columns, f"Missing required Excel column: {col}"
            assert set(df_list["Day"]) == {"Saturday", "Sunday"}
            assert set(df_list["Room Number"]) == {"Room 101", "Room 102"}
            assert set(df_list["Start Time"]) == {"10:00 AM", "02:00 PM"}
            assert set(df_list["End Time"]) == {"11:00 AM", "03:00 PM"}
    finally:
        app.dependency_overrides.clear()


def test_centralized_timetable_reassignment_and_overlap_conflicts():
    """
    Verify:
    - Conflict detection catches overlapping schedules for the same student (STUDENT_CONFLICT),
      overlapping faculty (FACULTY_CONFLICT), and overlapping room (ROOM_CONFLICT), warns cleanly,
      blocks saving invalid schedules (409), and preserves existing valid schedules.
    - Admin faculty reassignment and date/timing edits immediately reflect on teacher dashboards
      and teacher timetables, while non-admin teachers cannot edit other teachers' sessions.
    """
    from app.core.database import get_db
    from app.core.security import get_password_hash
    from app.models.models import User, Teacher, Subject, RemedialClass

    IsoSession = _make_isolated_db()

    def override_get_db():
        db = IsoSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        db = IsoSession()
        adm_u = User(username="tt_adm", email="tt_adm@u.edu", hashed_password=get_password_hash("AdminTT!2026"), role="TEACHER", is_active=True, is_admin=True)
        t1_u = User(username="tt_t1@u.edu", email="tt_t1@u.edu", hashed_password=get_password_hash("TeachTT1!2026"), role="TEACHER", is_active=True, is_admin=False)
        t2_u = User(username="tt_t2@u.edu", email="tt_t2@u.edu", hashed_password=get_password_hash("TeachTT2!2026"), role="TEACHER", is_active=True, is_admin=False)
        db.add_all([adm_u, t1_u, t2_u])
        db.flush()
        db.add(Teacher(user_id=adm_u.id, name="Admin TT", department="Admin", employee_id="EMP_TT_A", approval_status="APPROVED"))
        t1 = Teacher(user_id=t1_u.id, name="Prof. One", department="CS", employee_id="EMP_TT_1", approval_status="APPROVED")
        t2 = Teacher(user_id=t2_u.id, name="Prof. Two", department="CS", employee_id="EMP_TT_2", approval_status="APPROVED")
        db.add_all([t1, t2])
        db.commit()
        t1_id, t2_id = t1.id, t2.id
        db.close()

        with TestClient(app) as c:
            adm_h = {"Authorization": f"Bearer {c.post('/api/v1/auth/login', json={'username': 'tt_adm', 'password': 'AdminTT!2026'}).json()['access_token']}"}
            t1_h = {"Authorization": f"Bearer {c.post('/api/v1/auth/login', json={'username': 'tt_t1@u.edu', 'password': 'TeachTT1!2026'}).json()['access_token']}"}
            t2_h = {"Authorization": f"Bearer {c.post('/api/v1/auth/login', json={'username': 'tt_t2@u.edu', 'password': 'TeachTT2!2026'}).json()['access_token']}"}

            # Student 1AB23CS501 fails BOTH DBMS and CN; Student 1AB23CS502 fails ONLY ADA
            c.post("/api/v1/teacher/confirm-marksheet", headers=t1_h, json={
                "filename": "multi.xlsx",
                "file_type": "excel",
                "records": [
                    {"usn": "1AB23CS501", "name": "Overlap Stu", "subject": "DBMS", "marks": 10.0, "max_marks": 50.0, "semester": 5},
                    {"usn": "1AB23CS501", "name": "Overlap Stu", "subject": "CN", "marks": 12.0, "max_marks": 50.0, "semester": 5},
                    {"usn": "1AB23CS502", "name": "Other Stu", "subject": "ADA", "marks": 11.0, "max_marks": 50.0, "semester": 5},
                ],
                "criteria": {"DBMS": 20.0, "CN": 20.0, "ADA": 20.0},
                "max_marks_map": {"DBMS": 50.0, "CN": 50.0, "ADA": 50.0},
            })

            db_s = IsoSession()
            try:
                dbms_id = db_s.query(Subject).filter(Subject.code == "DBMS").first().id
                cn_id = db_s.query(Subject).filter(Subject.code == "CN").first().id
                ada_id = db_s.query(Subject).filter(Subject.code == "ADA").first().id
            finally:
                db_s.close()

            # Admin schedules DBMS for Prof. One on 2026-12-12 10:00 AM - 11:00 AM in Room 101
            cls1 = c.post("/api/v1/admin/timetable", headers=adm_h, json={
                "subject_id": dbms_id, "teacher_id": t1_id, "faculty_name": "Prof. One",
                "session_date": "2026-12-12", "start_time": "10:00 AM", "end_time": "11:00 AM",
                "classroom": "Room 101", "is_published": True,
            })
            assert cls1.status_code == 200
            cls1_id = cls1.json()["id"]

            # 1. Student overlap warning + block (CN scheduled at 10:30 AM - 11:30 AM with DIFFERENT room & DIFFERENT teacher!)
            stu_chk = c.post("/api/v1/admin/timetable/check-conflicts", headers=adm_h, json={
                "subject_id": cn_id, "teacher_id": t2_id, "faculty_name": "Prof. Two",
                "session_date": "2026-12-12", "start_time": "10:30 AM", "end_time": "11:30 AM",
                "classroom": "Room 202", "is_published": True,
            })
            assert stu_chk.status_code == 200
            assert stu_chk.json()["has_conflict"] is True
            assert stu_chk.json()["conflict_type"] == "STUDENT_CONFLICT"
            assert any("1AB23CS501" in s for s in stu_chk.json()["conflicts"][0]["affected_students"])

            stu_post = c.post("/api/v1/admin/timetable", headers=adm_h, json={
                "subject_id": cn_id, "teacher_id": t2_id, "faculty_name": "Prof. Two",
                "session_date": "2026-12-12", "start_time": "10:30 AM", "end_time": "11:30 AM",
                "classroom": "Room 202", "is_published": True,
            })
            assert stu_post.status_code == 409

            # 2. Faculty overlap check + block (ADA has non-overlapping student 502, Room 202, SAME teacher Prof. One)
            fac_chk = c.post("/api/v1/admin/timetable/check-conflicts", headers=adm_h, json={
                "subject_id": ada_id, "teacher_id": t1_id, "faculty_name": "Prof. One",
                "session_date": "2026-12-12", "start_time": "10:30 AM", "end_time": "11:30 AM",
                "classroom": "Room 202", "is_published": True,
            })
            assert fac_chk.status_code == 200
            assert fac_chk.json()["has_conflict"] is True
            assert fac_chk.json()["conflict_type"] == "FACULTY_CONFLICT"

            fac_post = c.post("/api/v1/admin/timetable", headers=adm_h, json={
                "subject_id": ada_id, "teacher_id": t1_id, "faculty_name": "Prof. One",
                "session_date": "2026-12-12", "start_time": "10:30 AM", "end_time": "11:30 AM",
                "classroom": "Room 202", "is_published": True,
            })
            assert fac_post.status_code == 409

            # Verify existing valid class was NOT deleted
            db_v = IsoSession()
            try:
                assert db_v.query(RemedialClass).count() == 1
            finally:
                db_v.close()

            # 3. Admin reassigns DBMS from Prof. One to Prof. Two, updates Room Number to Lab 305, and moves to Monday 2026-12-14 09:00 AM - 10:00 AM
            reassigned = c.put(f"/api/v1/admin/timetable/{cls1_id}", headers=adm_h, json={
                "teacher_id": t2_id,
                "room_number": "Lab 305",
                "session_date": "2026-12-14",
                "start_time": "09:00 AM",
                "end_time": "10:00 AM",
            })
            assert reassigned.status_code == 200
            r_data = reassigned.json()
            assert r_data["teacher_id"] == t2_id
            assert r_data["faculty_name"] == "Prof. Two"
            assert r_data["room_number"] == "Lab 305"
            assert r_data["classroom"] == "Lab 305"
            assert r_data["session_date"] == "2026-12-14"
            assert r_data["session_day"] == "Monday"

            # Verify reflected in Teacher dashboards, Consolidated list, Excel export (plus "Not Assigned" for CN/ADA),
            # and Teacher 1 cannot edit reassigned class
            t1_tt = c.get("/api/v1/timetable?semester=5", headers=t1_h).json()
            t2_tt = c.get("/api/v1/timetable?semester=5", headers=t2_h).json()
            t2_dash = c.get("/api/v1/teacher/dashboard?semester=5", headers=t2_h).json()
            assert len(t1_tt) == 0
            assert len(t2_tt) == 1 and t2_tt[0]["id"] == cls1_id and t2_tt[0]["room_number"] == "Lab 305"
            assert len(t2_dash["assigned_classes"]) == 1 and t2_dash["assigned_classes"][0]["room_number"] == "Lab 305"

            cons_after = c.get("/api/v1/admin/remedial-list?semester=5", headers=adm_h).json()
            by_code = {rec["subject_code"]: rec for rec in cons_after["records"]}
            assert by_code["DBMS"]["room_number"] == "Lab 305"
            assert by_code["DBMS"]["faculty_name"] == "Prof. Two"
            assert by_code["DBMS"]["start_time"] == "09:00 AM"
            assert by_code["DBMS"]["end_time"] == "10:00 AM"
            assert by_code["CN"]["faculty_name"] == "Not Assigned"
            assert by_code["CN"]["room_number"] == "Not Assigned"
            assert by_code["CN"]["start_time"] == "Not Assigned"
            assert by_code["CN"]["end_time"] == "Not Assigned"
            assert by_code["CN"]["session_day"] == "Not Assigned"

            import io
            import pandas as pd
            xl2 = c.get("/api/v1/admin/remedial-list/export/excel?semester=5", headers=adm_h)
            assert xl2.status_code == 200
            df2 = pd.read_excel(io.BytesIO(xl2.content), sheet_name="University Remedial List")
            dbms_row = df2[df2["Subject"] == "DBMS"].iloc[0]
            cn_row = df2[df2["Subject"] == "CN"].iloc[0]
            assert dbms_row["Room Number"] == "Lab 305"
            assert dbms_row["Assigned Teacher / Faculty Name"] == "Prof. Two"
            assert cn_row["Room Number"] == "Not Assigned"
            assert cn_row["Assigned Teacher / Faculty Name"] == "Not Assigned"
            assert cn_row["Remedial Date"] == "Not Assigned"

            # Verify room_number / classroom alias synchronization and mismatch rejection (400)
            mismatch_chk = c.post("/api/v1/admin/timetable/check-conflicts", headers=adm_h, json={
                "subject_id": ada_id, "teacher_id": t2_id, "faculty_name": "Prof. Two",
                "session_date": "2026-12-15", "start_time": "10:00 AM", "end_time": "11:00 AM",
                "classroom": "Room 101", "room_number": "Lab 999", "is_published": True,
            })
            assert mismatch_chk.status_code == 400
            mismatch_create = c.post("/api/v1/admin/timetable", headers=adm_h, json={
                "subject_id": ada_id, "teacher_id": t2_id, "faculty_name": "Prof. Two",
                "session_date": "2026-12-15", "start_time": "10:00 AM", "end_time": "11:00 AM",
                "classroom": "Room 101", "room_number": "Lab 999", "is_published": True,
            })
            assert mismatch_create.status_code == 400
            mismatch_update = c.put(f"/api/v1/admin/timetable/{cls1_id}", headers=adm_h, json={
                "classroom": "Room 101", "room_number": "Lab 999",
            })
            assert mismatch_update.status_code == 400
            empty_both_update = c.put(f"/api/v1/admin/timetable/{cls1_id}", headers=adm_h, json={
                "classroom": "", "room_number": "",
            })
            assert empty_both_update.status_code == 400

            # Safe empty-optional fallback when only one of classroom or room_number is non-empty
            safe_create = c.post("/api/v1/admin/timetable", headers=adm_h, json={
                "subject_id": ada_id, "teacher_id": t2_id, "faculty_name": "Prof. Two",
                "session_date": "2026-12-15", "start_time": "10:00 AM", "end_time": "11:00 AM",
                "classroom": "Room 405", "room_number": "", "is_published": True,
            })
            assert safe_create.status_code == 200
            assert safe_create.json()["classroom"] == "Room 405"
            assert safe_create.json()["room_number"] == "Room 405"

            assert c.put(f"/api/v1/timetable/{cls1_id}", headers=t1_h, json={"classroom": "Room 999"}).status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_schema_migration_adds_subject_teacher_id_to_legacy_db():
    """Verify ensure_schema_updates safely adds subjects.teacher_id without losing existing subjects."""
    from sqlalchemy import create_engine, inspect, text
    from app.core.database import ensure_schema_updates

    legacy_engine = create_engine("sqlite:///:memory:")
    with legacy_engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE subjects (id INTEGER PRIMARY KEY, code VARCHAR(50) NOT NULL, "
            "name VARCHAR(150) NOT NULL, department VARCHAR(100) NOT NULL, semester INTEGER NOT NULL)"
        ))
        conn.execute(text(
            "INSERT INTO subjects (id, code, name, department, semester) "
            "VALUES (1, 'DBMS', 'Database Management Systems', 'CS', 5)"
        ))

    ensure_schema_updates(legacy_engine)
    cols = {c["name"] for c in inspect(legacy_engine).get_columns("subjects")}
    assert "teacher_id" in cols

    with legacy_engine.connect() as conn:
        row = conn.execute(text("SELECT code, name FROM subjects WHERE id = 1")).fetchone()
        assert row[0] == "DBMS" and row[1] == "Database Management Systems"

if __name__ == "__main__":
    pytest.main(["-v", __file__])

