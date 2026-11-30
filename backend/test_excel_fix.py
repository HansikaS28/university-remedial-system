import os
import sys
import pandas as pd

backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.core.database import SessionLocal, engine, Base
from app.models.models import Student, Subject, StudentMark, EligibilityCriteria, MarksheetUpload
from app.services.file_parser import FileParserService
from app.services.marks_analyzer import MarksAnalyzerService

def run_tests():
    print("=" * 65)
    print("TESTING EXCEL UPLOAD, PARSING, DUPLICATE VALIDATION & SEPARATION")
    print("=" * 65)

    sample_excel = os.path.join(backend_dir, "sample_files", "dummy_test_marksheet.xlsx")
    assert os.path.exists(sample_excel), f"File {sample_excel} does not exist!"

    # 1. Test Excel Parsing
    print("\n[STEP 1] Testing Excel parsing of 15 rows with 5 students & 3 subjects...")
    preview = FileParserService.parse_file(sample_excel, "dummy_test_marksheet.xlsx")

    print(f"   Detected Subjects: {preview.detected_subjects}")
    print(f"   Total Records Extracted: {preview.total_records}")
    print(f"   Unique Students Count: {preview.unique_students}")

    assert preview.total_records == 15, f"Expected 15 records, got {preview.total_records}"
    assert preview.unique_students == 5, f"Expected 5 unique students, got {preview.unique_students}"
    assert preview.detected_subjects == ["Mathematics", "DBMS", "Computer Networks"], f"Unexpected subjects: {preview.detected_subjects}"

    # Verify subject names are strings, not 0
    for r in preview.records:
        assert isinstance(r.subject, str), f"Subject {r.subject} is not a string!"
        assert r.subject in ["Mathematics", "DBMS", "Computer Networks"], f"Invalid subject: {r.subject}"
        assert r.marks > 0, f"Marks should be > 0, got {r.marks}"
    print("✔ [STEP 1 PASSED] Subjects correctly extracted as strings, marks parsed as floats.")

    # 2. Test Duplicate Validation
    print("\n[STEP 2] Testing duplicate validation logic...")
    # Repeated USN across DIFFERENT subjects must NOT be marked duplicate
    for r in preview.records:
        assert r.is_duplicate is False, f"Record for USN {r.usn} and subject {r.subject} was wrongly marked duplicate!"
    print("✔ [STEP 2A PASSED] Repeated USNs across different subjects are accepted as VALID.")

    # Test that genuine duplicate (same USN + same subject) IS flagged
    dup_data = [
        {'USN': '1AB23CS001', 'Student Name': 'Aarav Sharma', 'Subject': 'Mathematics', 'Marks': 32},
        {'USN': '1AB23CS001', 'Student Name': 'Aarav Sharma', 'Subject': 'Mathematics', 'Marks': 35}, # Duplicate!
        {'USN': '1AB23CS001', 'Student Name': 'Aarav Sharma', 'Subject': 'DBMS', 'Marks': 45},
    ]
    df_dup = pd.DataFrame(dup_data)
    dup_preview = FileParserService._parse_dataframe(df_dup, "dup_test.xlsx", "excel")
    assert dup_preview.records[0].is_duplicate is False
    assert dup_preview.records[1].is_duplicate is True, "Genuine duplicate USN+Subject was not flagged!"
    assert dup_preview.records[2].is_duplicate is False
    print("✔ [STEP 2B PASSED] Genuine duplicate (same USN + same Subject) successfully detected and flagged.")

    # 3. Test Marks Segregation & Save
    print("\n[STEP 3] Testing Confirmation, Saving & Automatic Segregation (Threshold: 40)...")
    db = SessionLocal()
    try:
        criteria_map = {
            "Mathematics": 40.0,
            "DBMS": 40.0,
            "Computer Networks": 40.0
        }

        save_result = MarksAnalyzerService.evaluate_and_save_marks(
            db=db,
            records=[r.model_dump() for r in preview.records],
            criteria_map=criteria_map
        )

        print(f"   Processed Unique Students: {save_result['processed_students']}")
        print(f"   Total Mark Evaluations Saved: {save_result['total_evaluations']}")

        assert save_result["processed_students"] == 5, f"Expected 5 unique students, got {save_result['processed_students']}"
        assert save_result["total_evaluations"] == 15, f"Expected 15 marks evaluations, got {save_result['total_evaluations']}"
        print("✔ [STEP 3 PASSED] 5 unique students and 15 subject-marks saved.")

        # 4. Verify Individual Student Segregation
        print("\n[STEP 4] Verifying individual student segregation against criteria (40)...")
        expected_results = {
            "1AB23CS001": { # Aarav Sharma
                "name": "Aarav Sharma",
                "Mathematics": (32.0, "REMEDIAL REQUIRED"),
                "DBMS": (45.0, "ELIGIBLE"),
                "Computer Networks": (28.0, "REMEDIAL REQUIRED")
            },
            "1AB23CS002": { # Diya Rao
                "name": "Diya Rao",
                "Mathematics": (78.0, "ELIGIBLE"),
                "DBMS": (82.0, "ELIGIBLE"),
                "Computer Networks": (74.0, "ELIGIBLE")
            },
            "1AB23CS003": { # Ishaan Kumar
                "name": "Ishaan Kumar",
                "Mathematics": (39.0, "REMEDIAL REQUIRED"),
                "DBMS": (31.0, "REMEDIAL REQUIRED"),
                "Computer Networks": (66.0, "ELIGIBLE")
            },
            "1AB23CS004": { # Meera Nair
                "name": "Meera Nair",
                "Mathematics": (91.0, "ELIGIBLE"),
                "DBMS": (67.0, "ELIGIBLE"),
                "Computer Networks": (88.0, "ELIGIBLE")
            },
            "1AB23CS005": { # Rohan Patel
                "name": "Rohan Patel",
                "Mathematics": (24.0, "REMEDIAL REQUIRED"),
                "DBMS": (55.0, "ELIGIBLE"),
                "Computer Networks": (35.0, "REMEDIAL REQUIRED")
            }
        }

        for usn, expected in expected_results.items():
            student = db.query(Student).filter(Student.usn == usn).first()
            assert student is not None, f"Student {usn} not found in DB!"
            print(f"   Checking student {student.name} ({usn}):")

            report = MarksAnalyzerService.get_student_report(db, student.id)
            marks_dict = {}
            for m in report.marks:
                marks_dict[m.subject_code] = (m.marks_obtained, m.status)
                marks_dict[m.subject_name] = (m.marks_obtained, m.status)

            for sub, (exp_marks, exp_status) in [("Mathematics", expected["Mathematics"]),
                                                 ("DBMS", expected["DBMS"]),
                                                 ("Computer Networks", expected["Computer Networks"])]:
                actual_marks, actual_status = marks_dict[sub]
                print(f"      {sub}: {actual_marks} -> {actual_status}")
                assert actual_marks == exp_marks, f"{usn} {sub} marks mismatch: {actual_marks} != {exp_marks}"
                assert actual_status == exp_status, f"{usn} {sub} status mismatch: {actual_status} != {exp_status}"

        print("✔ [STEP 4 PASSED] Every student mark and eligibility status strictly matches expected results.")

        # 5. Verify Subject-wise Remedial Rosters
        print("\n[STEP 5] Verifying Subject-wise Remedial Counts...")
        remedial_lists = MarksAnalyzerService.get_subject_remedial_lists(db, semester=5)
        rem_counts = {}
        for l in remedial_lists:
            rem_counts[l.subject_code] = l.total_remedial_students
            rem_counts[l.subject_name] = l.total_remedial_students
        print(f"   Subject Remedial Counts: {rem_counts}")

        assert rem_counts.get("Mathematics") == 3, f"Expected 3 remedial in Math, got {rem_counts.get('Mathematics')}"
        assert rem_counts.get("DBMS") == 1, f"Expected 1 remedial in DBMS, got {rem_counts.get('DBMS')}"
        assert rem_counts.get("Computer Networks") == 2 or rem_counts.get("CN") == 2, f"Expected 2 remedial in CN, got {rem_counts.get('Computer Networks')}"

        # Check student names in remedial lists
        math_list = next(l for l in remedial_lists if l.subject_code == "Mathematics" or l.subject_name == "Mathematics")
        math_names = [s.name for s in math_list.students]
        assert "Aarav Sharma" in math_names
        assert "Ishaan Kumar" in math_names
        assert "Rohan Patel" in math_names
        print(f"   Mathematics Remedial Students: {math_names} (Count: {len(math_names)})")

        dbms_list = next(l for l in remedial_lists if l.subject_code == "DBMS" or l.subject_name == "DBMS")
        dbms_names = [s.name for s in dbms_list.students]
        assert dbms_names == ["Ishaan Kumar"]
        print(f"   DBMS Remedial Students: {dbms_names} (Count: {len(dbms_names)})")

        cn_list = next(l for l in remedial_lists if l.subject_code in ["CN", "Computer Networks"] or l.subject_name in ["CN", "Computer Networks"])
        cn_names = [s.name for s in cn_list.students]
        assert "Aarav Sharma" in cn_names
        assert "Rohan Patel" in cn_names
        print(f"   Computer Networks Remedial Students: {cn_names} (Count: {len(cn_names)})")

        print("✔ [STEP 5 PASSED] Subject-wise remedial rosters match expected counts (Math: 3, DBMS: 1, CN: 2).")

    finally:
        db.close()

    print("\n" + "=" * 65)
    print("ALL TESTS PASSED WITH 100% SUCCESS!")
    print("=" * 65)

if __name__ == "__main__":
    run_tests()
