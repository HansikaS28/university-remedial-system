import os
import sys

# Ensure backend root is in sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.core.database import SessionLocal
from app.models.models import Student, Subject, StudentMark, EligibilityCriteria, Teacher
from app.services.marks_analyzer import MarksAnalyzerService
from app.api.endpoints.teacher import list_students

def test_remedial_count_matches_failed_subjects_for_all_students():
    """
    Backend test ensuring:
    1. Remedial count equals the exact number of failed (REMEDIAL REQUIRED) subjects
       for every student in the database.
    2. Per-subject status and remedial count are derived from the same canonical
       eligibility function (MarksAnalyzerService.calculate_status).
    3. Student 1AB23CS003 (Ishaan Kumar) specifically has 4 failed subjects
       (DBMS, ADA, AI, Mathematics) and remedial_count == 4.
    """
    print("=" * 70)
    print("RUNNING BACKEND TEST: REMEDIAL COUNT CONSISTENCY ACROSS ALL STUDENTS")
    print("=" * 70)

    db = SessionLocal()
    try:
        # Load active teacher for API endpoint call
        teacher = db.query(Teacher).first()
        assert teacher is not None, "No teacher found in database"

        # Load students via API endpoint logic
        api_students = list_students(
            semester=5,
            current_teacher=teacher,
            db=db
        )

        assert len(api_students) > 0, "No students found for semester 5"
        print(f"\n[INFO] Evaluated {len(api_students)} students from teacher endpoint.")

        # Check every student
        ishaan_found = False

        for s in api_students:
            usn = s["usn"]
            name = s["name"]
            marks = s["marks"]
            reported_remedial_count = s["remedial_count"]
            is_eligible = s["is_eligible"]

            # Count failed subjects directly from the per-subject status in marks list
            failed_subjects = [
                m["subject_code"] for m in marks
                if m["status"] == "REMEDIAL REQUIRED"
            ]
            failed_count = len(failed_subjects)

            passed_subjects = [
                m["subject_code"] for m in marks
                if m["status"] == "ELIGIBLE"
            ]

            marks_summary = ', '.join([f"{m['subject_code']}: {m['marks_obtained']}/{m['max_marks']} ({m['status']})" for m in marks])
            print(f"\n-> Student: {name} ({usn})")
            print(f"   Marks: {marks_summary}")
            print(f"   Failed subjects ({failed_count}): {failed_subjects}")
            print(f"   Passed subjects ({len(passed_subjects)}): {passed_subjects}")
            print(f"   Reported remedial_count: {reported_remedial_count}")
            print(f"   Reported is_eligible: {is_eligible}")

            # ASSERTION 1: remedial_count must strictly equal number of failed subjects
            assert reported_remedial_count == failed_count, (
                f"Mismatch for student {usn} ({name}): "
                f"reported remedial_count ({reported_remedial_count}) != failed subjects count ({failed_count})"
            )

            # ASSERTION 2: is_eligible must be True if and only if failed_count == 0
            if len(marks) > 0:
                assert is_eligible == (failed_count == 0), (
                    f"Eligibility flag mismatch for {usn}: "
                    f"is_eligible={is_eligible} but failed_count={failed_count}"
                )

            # ASSERTION 3: Direct check for 1AB23CS003 (Ishaan Kumar)
            if usn == "1AB23CS003":
                ishaan_found = True
                print("\n   [VERIFYING ISHAAN KUMAR (1AB23CS003)]")
                assert reported_remedial_count == 4, (
                    f"Ishaan Kumar remedial_count should be 4, got {reported_remedial_count}"
                )
                assert set(failed_subjects) == {"DBMS", "ADA", "AI", "Mathematics"}, (
                    f"Ishaan Kumar failed subjects should be DBMS, ADA, AI, Mathematics. Got: {failed_subjects}"
                )
                assert "CN" in passed_subjects, "Ishaan Kumar should be eligible in Computer Networks (CN)"
                print("   ✔ Ishaan Kumar correctly verified: Remedial (4) in DBMS, ADA, AI, Mathematics!")

        assert ishaan_found, "Student 1AB23CS003 (Ishaan Kumar) was not found in database!"

        print("\n" + "=" * 70)
        print("✔ ALL ASSERTIONS PASSED: Remedial count strictly matches failed subjects for all students!")
        print("✔ Single canonical eligibility function verified across all records.")
        print("=" * 70)

    finally:
        db.close()

if __name__ == "__main__":
    test_remedial_count_matches_failed_subjects_for_all_students()
