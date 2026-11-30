import asyncio
import os
import sys
import httpx
from app.main import app
from app.services.marks_analyzer import MarksAnalyzerService
from app.services.file_parser import FileParserService
from app.services.timetable_service import TimetableService
from app.core.database import SessionLocal

async def main():
    print("=== STARTING FULL BACKEND INTEGRATION TEST SUITE ===")
    passed = 0
    failed = 0

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Health check
        try:
            r = await client.get("/health")
            assert r.status_code == 200, f"Expected 200, got {r.status_code}"
            assert r.json() == {"status": "healthy"}
            print("✔ TEST 1: Health Check Passed")
            passed += 1
        except Exception as e:
            print(f"❌ TEST 1 FAILED: {e}")
            failed += 1

        # 2. Teacher Login
        teacher_token = None
        try:
            r = await client.post("/api/v1/auth/login", json={"username": "teacher", "password": "teacher@123"})
            assert r.status_code == 200, f"Expected 200, got {r.status_code}"
            data = r.json()
            assert data["role"] == "TEACHER"
            assert "access_token" in data
            teacher_token = data["access_token"]
            print("✔ TEST 2: Teacher Login & JWT Auth Passed")
            passed += 1
        except Exception as e:
            print(f"❌ TEST 2 FAILED: {e}")
            failed += 1

        # 3. Student Login
        student_token = None
        try:
            r = await client.post("/api/v1/auth/login", json={"username": "1AB23CS001", "password": "1ab23cs001@123"})
            assert r.status_code == 200, f"Expected 200, got {r.status_code}"
            data = r.json()
            assert data["role"] == "STUDENT"
            assert data["username"] == "1AB23CS001"
            student_token = data["access_token"]
            print("✔ TEST 3: Student Login (USN Mapped) Passed")
            passed += 1
        except Exception as e:
            print(f"❌ TEST 3 FAILED: {e}")
            failed += 1

        # 4. Invalid Login
        try:
            r = await client.post("/api/v1/auth/login", json={"username": "teacher", "password": "wrongpassword"})
            assert r.status_code == 401
            print("✔ TEST 4: Invalid Authentication Handling Passed")
            passed += 1
        except Exception as e:
            print(f"❌ TEST 4 FAILED: {e}")
            failed += 1

        # 5. Teacher Dashboard & Metrics
        try:
            headers = {"Authorization": f"Bearer {teacher_token}"}
            r = await client.get("/api/v1/teacher/dashboard?semester=5", headers=headers)
            assert r.status_code == 200
            data = r.json()
            assert data["total_students"] >= 5
            assert "subject_breakdown" in data
            print(f"✔ TEST 5: Teacher Dashboard Stats Passed (Total: {data['total_students']}, Remedial: {data['remedial_students']})")
            passed += 1
        except Exception as e:
            print(f"❌ TEST 5 FAILED: {e}")
            failed += 1

        # 6. Student Dashboard & Segregation Check
        try:
            s_headers = {"Authorization": f"Bearer {student_token}"}
            r = await client.get("/api/v1/student/dashboard", headers=s_headers)
            assert r.status_code == 200
            dash = r.json()
            assert dash["usn"] == "1AB23CS001"
            assert dash["remedial_count"] >= 1
            assert dash["is_fully_eligible"] is False

            marks_r = await client.get("/api/v1/student/marks", headers=s_headers)
            assert marks_r.status_code == 200
            marks_list = marks_r.json()
            status_map = {m["subject_code"]: m["status"] for m in marks_list}
            assert status_map["DBMS"] == "REMEDIAL REQUIRED"
            assert status_map["ADA"] == "REMEDIAL REQUIRED"
            assert status_map["CN"] == "ELIGIBLE"
            assert status_map["AI"] == "ELIGIBLE"
            print("✔ TEST 6: Student Segregation & Marks Table Passed (DBMS/ADA: Remedial, CN/AI: Eligible)")
            passed += 1
        except Exception as e:
            print(f"❌ TEST 6 FAILED: {e}")
            failed += 1

        # 7. Fully Eligible Student (Priya)
        try:
            p_resp = await client.post("/api/v1/auth/login", json={"username": "1AB23CS002", "password": "1ab23cs002@123"})
            p_token = p_resp.json()["access_token"]
            p_headers = {"Authorization": f"Bearer {p_token}"}
            r = await client.get("/api/v1/student/schedule", headers=p_headers)
            assert r.status_code == 200
            p_data = r.json()
            assert p_data["status"] == "ALL_ELIGIBLE"
            assert "Congratulations" in p_data["message"]
            print("✔ TEST 7: Fully Eligible Student Status & Congratulations Message Passed")
            passed += 1
        except Exception as e:
            print(f"❌ TEST 7 FAILED: {e}")
            failed += 1

        # 8. File Parsers (Excel, CSV, Word, PDF)
        sample_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_files")
        try:
            # Excel
            p_excel = FileParserService.parse_file(os.path.join(sample_dir, "sample_marksheet.xlsx"), "sample.xlsx")
            assert p_excel.total_records >= 5
            # CSV
            p_csv = FileParserService.parse_file(os.path.join(sample_dir, "sample_marksheet.csv"), "sample.csv")
            assert p_csv.total_records >= 5
            # Word
            p_docx = FileParserService.parse_file(os.path.join(sample_dir, "sample_marksheet.docx"), "sample.docx")
            assert p_docx.total_records >= 5
            # PDF
            p_pdf = FileParserService.parse_file(os.path.join(sample_dir, "sample_marksheet.pdf"), "sample.pdf")
            assert p_pdf.total_records >= 5
            print(f"✔ TEST 8: File Parsers Passed (Excel: {p_excel.total_records}, CSV: {p_csv.total_records}, DOCX: {p_docx.total_records}, PDF: {p_pdf.total_records})")
            passed += 1
        except Exception as e:
            print(f"❌ TEST 8 FAILED: {e}")
            failed += 1

        # 9. Timetable Conflict Detection
        db = SessionLocal()
        try:
            conflict = TimetableService.check_conflicts(
                db=db,
                session_date="2026-12-05",
                start_time_str="10:30 AM",
                end_time_str="11:30 AM",
                classroom="Room 204",
                faculty_name="Prof. Other"
            )
            assert conflict.has_conflict is True
            assert conflict.conflict_type == "ROOM_CONFLICT"
            print("✔ TEST 9: Timetable Overlap & Classroom Conflict Detection Passed")
            passed += 1
        except Exception as e:
            print(f"❌ TEST 9 FAILED: {e}")
            failed += 1
        finally:
            db.close()

        # 10. Student Schedule Visibility Check (Only published classes shown)
        try:
            s_sched_r = await client.get("/api/v1/student/schedule", headers={"Authorization": f"Bearer {student_token}"})
            assert s_sched_r.status_code == 200
            s_sched = s_sched_r.json()
            assert s_sched["status"] == "SCHEDULED"
            # Rahul has remedial in DBMS and ADA (both are published). CN is draft/unpublished.
            subject_codes = [s["subject_code"] for s in s_sched["schedules"]]
            assert "DBMS" in subject_codes
            assert "ADA" in subject_codes
            assert "CN" not in subject_codes # Draft CN should NOT be visible to student!
            print("✔ TEST 10: Student Schedule Visibility (Only Published Sessions) Passed")
            passed += 1
        except Exception as e:
            print(f"❌ TEST 10 FAILED: {e}")
            failed += 1

    print(f"\n=== TEST SUMMARY: {passed} PASSED, {failed} FAILED ===")
    if failed > 0:
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
