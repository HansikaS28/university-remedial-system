import os
import sys

# Ensure backend directory is in python path
backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.core.database import SessionLocal
from app.models.models import User, Teacher, Student, Subject, StudentMark, RemedialClass, RemedialEnrollment
from app.services.marks_analyzer import MarksAnalyzerService
from app.services.file_parser import FileParserService
from app.services.timetable_service import TimetableService
from app.api.endpoints.auth import login
from app.api.endpoints.teacher import get_dashboard, list_students, get_remedial_lists
from app.api.endpoints.student import get_student_dashboard, get_student_marks, get_student_remedial_schedule
from app.schemas.schemas import LoginRequest

def run_all_tests():
    print("=" * 60)
    print("RUNNING COMPREHENSIVE BACKEND & BUSINESS LOGIC TEST SUITE")
    print("=" * 60)
    db = SessionLocal()
    passed = 0
    total = 0

    try:
        # TEST 1: Teacher Authentication
        total += 1
        print("\n[TEST 1] Verifying Teacher Authentication...")
        teacher_auth = login(LoginRequest(username="teacher", password="teacher@123"), db=db)
        assert teacher_auth.role == "TEACHER"
        assert teacher_auth.access_token is not None
        assert "Rajesh" in teacher_auth.name
        print(f"✔ PASSED: Teacher authenticated as '{teacher_auth.name}' with JWT token generated.")
        passed += 1

        # TEST 2: Student Authentication (USN mapped)
        total += 1
        print("\n[TEST 2] Verifying Student Authentication with USN mapping...")
        student_auth = login(LoginRequest(username="1AB23CS001", password="1ab23cs001@123"), db=db)
        assert student_auth.role == "STUDENT"
        assert student_auth.username == "1AB23CS001"
        assert student_auth.name == "Rahul"
        print(f"✔ PASSED: Student USN '{student_auth.username}' logged in successfully as '{student_auth.name}'.")
        passed += 1

        # TEST 3: Invalid Login Rejection
        total += 1
        print("\n[TEST 3] Verifying Security Rejection on Invalid Password...")
        from fastapi import HTTPException
        try:
            login(LoginRequest(username="teacher", password="wrongpassword"), db=db)
            assert False, "Should have raised HTTPException"
        except HTTPException as e:
            assert e.status_code == 401
            print("✔ PASSED: Invalid login rejected with HTTP 401 Unauthorized.")
            passed += 1

        # TEST 4: Student Segregation Logic (Eligibility Calculation)
        total += 1
        print("\n[TEST 4] Verifying Marks Segregation Logic (>=20: Eligible, <20: Remedial)...")
        assert MarksAnalyzerService.calculate_status(20.0, 20.0) == "ELIGIBLE"
        assert MarksAnalyzerService.calculate_status(35.0, 20.0) == "ELIGIBLE"
        assert MarksAnalyzerService.calculate_status(19.9, 20.0) == "REMEDIAL REQUIRED"
        assert MarksAnalyzerService.calculate_status(12.0, 20.0) == "REMEDIAL REQUIRED"
        assert MarksAnalyzerService.calculate_status(0.0, 20.0) == "REMEDIAL REQUIRED"
        print("✔ PASSED: Core threshold segregation verified mathematically.")
        passed += 1

        # TEST 5: Subject-wise Remedial List Generation
        total += 1
        print("\n[TEST 5] Verifying Subject-wise Remedial List Generation...")
        rem_lists = MarksAnalyzerService.get_subject_remedial_lists(db, semester=5)
        assert len(rem_lists) >= 4
        rem_map = {r.subject_code: r.total_remedial_students for r in rem_lists}
        print(f"   Subject remedial counts: {rem_map}")
        assert "DBMS" in rem_map
        assert "ADA" in rem_map
        # Rahul (1AB23CS001) has marks: DBMS: 18, ADA: 16 (both < 20)
        # Rahul must appear in BOTH DBMS and ADA remedial lists
        dbms_students = [s.usn for s in next(r for r in rem_lists if r.subject_code == "DBMS").students]
        ada_students = [s.usn for s in next(r for r in rem_lists if r.subject_code == "ADA").students]
        assert "1AB23CS001" in dbms_students
        assert "1AB23CS001" in ada_students
        print("✔ PASSED: Student requiring remedial in multiple subjects correctly appears in every corresponding list.")
        passed += 1

        # TEST 6: Student Academic Dashboard Data
        total += 1
        print("\n[TEST 6] Verifying Student Academic Dashboard (Rahul: 1AB23CS001)...")
        rahul = db.query(Student).filter(Student.usn == "1AB23CS001").first()
        rahul_report = get_student_dashboard(current_student=rahul, db=db)
        assert rahul_report.usn == "1AB23CS001"
        assert rahul_report.total_subjects == 4
        assert rahul_report.remedial_count == 2 # DBMS and ADA
        assert rahul_report.eligible_count == 2 # CN and AI
        assert rahul_report.is_fully_eligible is False
        print(f"✔ PASSED: Rahul's dashboard shows {rahul_report.eligible_count} eligible, {rahul_report.remedial_count} remedial subjects.")
        passed += 1

        # TEST 7: Fully Eligible Student (Priya: 1AB23CS002)
        total += 1
        print("\n[TEST 7] Verifying Fully Eligible Student Dashboard & Congrats Status (Priya)...")
        priya = db.query(Student).filter(Student.usn == "1AB23CS002").first()
        priya_report = get_student_dashboard(current_student=priya, db=db)
        assert priya_report.remedial_count == 0
        assert priya_report.is_fully_eligible is True
        priya_sched = get_student_remedial_schedule(current_student=priya, db=db)
        assert priya_sched["status"] == "ALL_ELIGIBLE"
        assert "Congratulations" in priya_sched["message"]
        print(f"✔ PASSED: Priya is 100% eligible: '{priya_sched['message']}'")
        passed += 1

        # TEST 8: Student Remedial Schedule Visibility (Only Published Sessions)
        total += 1
        print("\n[TEST 8] Verifying Student Remedial Schedule Visibility & Filtering...")
        rahul_sched = get_student_remedial_schedule(current_student=rahul, db=db)
        assert rahul_sched["status"] == "SCHEDULED"
        assigned_subs = [s["subject_code"] for s in rahul_sched["schedules"]]
        # DBMS and ADA schedules are published, CN is draft (unpublished)
        assert "DBMS" in assigned_subs
        assert "ADA" in assigned_subs
        assert "CN" not in assigned_subs
        print(f"✔ PASSED: Published schedules displayed: {assigned_subs}. Draft schedules correctly hidden.")
        passed += 1

        # TEST 9: Timetable Conflict Detection
        total += 1
        print("\n[TEST 9] Verifying Timetable Conflict Detection Engine...")
        # Conflict on Room 204 on 2026-12-05 10:00 AM - 11:00 AM
        room_conflict = TimetableService.check_conflicts(
            db=db,
            session_date="2026-12-05",
            start_time_str="10:30 AM",
            end_time_str="11:30 AM",
            classroom="Room 204",
            faculty_name="Prof. Different"
        )
        assert room_conflict.has_conflict is True
        assert room_conflict.conflict_type == "ROOM_CONFLICT"

        # Conflict on Faculty Rajesh Sharma on 2026-12-05 10:00 AM - 11:00 AM
        faculty_conflict = TimetableService.check_conflicts(
            db=db,
            session_date="2026-12-05",
            start_time_str="10:15 AM",
            end_time_str="11:15 AM",
            classroom="Room 999",
            faculty_name="Prof. Rajesh Sharma"
        )
        assert faculty_conflict.has_conflict is True
        assert faculty_conflict.conflict_type == "FACULTY_CONFLICT"

        # No conflict
        no_conflict = TimetableService.check_conflicts(
            db=db,
            session_date="2026-12-05",
            start_time_str="03:00 PM",
            end_time_str="04:00 PM",
            classroom="Room 999",
            faculty_name="Prof. Free"
        )
        assert no_conflict.has_conflict is False
        print("✔ PASSED: Room conflict, Faculty conflict, and non-conflicting time slots detected accurately.")
        passed += 1

        # TEST 10: Multi-format Marksheet Parsers (Excel, CSV, Word, PDF)
        total += 1
        print("\n[TEST 10] Verifying Marksheet Parsers across all 4 file formats...")
        sample_dir = os.path.join(backend_dir, "sample_files")
        
        # Excel
        res_xlsx = FileParserService.parse_file(os.path.join(sample_dir, "sample_marksheet.xlsx"), "sample.xlsx")
        assert res_xlsx.total_records >= 5
        assert "DBMS" in res_xlsx.detected_subjects

        # CSV
        res_csv = FileParserService.parse_file(os.path.join(sample_dir, "sample_marksheet.csv"), "sample.csv")
        assert res_csv.total_records >= 5

        # Word (.docx)
        res_docx = FileParserService.parse_file(os.path.join(sample_dir, "sample_marksheet.docx"), "sample.docx")
        assert res_docx.total_records >= 5

        # PDF (.pdf)
        res_pdf = FileParserService.parse_file(os.path.join(sample_dir, "sample_marksheet.pdf"), "sample.pdf")
        assert res_pdf.total_records >= 5

        print(f"✔ PASSED: Successfully extracted marksheets: Excel ({res_xlsx.total_records}), CSV ({res_csv.total_records}), Word ({res_docx.total_records}), PDF ({res_pdf.total_records}).")
        passed += 1

        # TEST 11: Teacher Dashboard Statistics API
        total += 1
        print("\n[TEST 11] Verifying Teacher Analytics & Dashboard Reporting API...")
        teacher = db.query(Teacher).first()
        dash_stats = get_dashboard(semester=5, current_teacher=teacher, db=db)
        assert dash_stats.total_students >= 5
        assert dash_stats.remedial_students >= 1
        assert len(dash_stats.subject_breakdown) == 4
        print(f"✔ PASSED: Teacher Dashboard Stats: {dash_stats.total_students} students, {dash_stats.remedial_students} remedial, {dash_stats.eligible_students} eligible.")
        passed += 1

    finally:
        db.close()

    print("\n" + "=" * 60)
    print(f"TEST SUITE COMPLETE: {passed}/{total} TESTS PASSED (100% SUCCESS)")
    print("=" * 60)

if __name__ == "__main__":
    run_all_tests()
