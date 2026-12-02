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

if __name__ == "__main__":
    pytest.main(["-v", __file__])

