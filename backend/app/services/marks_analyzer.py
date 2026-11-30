from typing import List, Dict, Any, Tuple
from sqlalchemy.orm import Session
from app.models.models import Student, Subject, StudentMark, EligibilityCriteria, RemedialClass, MarksheetUpload
from app.schemas.schemas import (
    StudentMarksResponse,
    StudentSubjectMarkDetail,
    SubjectRemedialList,
    SubjectRemedialStudent,
    TeacherDashboardStats
)

class MarksAnalyzerService:
    @staticmethod
    def calculate_status(marks_obtained: float, min_criteria: float) -> str:
        if marks_obtained >= min_criteria:
            return "ELIGIBLE"
        else:
            return "REMEDIAL REQUIRED"

    @staticmethod
    def evaluate_and_save_marks(
        db: Session,
        records: List[Dict[str, Any]],
        criteria_map: Dict[str, float],
        marksheet_id: int = None
    ) -> Dict[str, Any]:
        """
        Processes extracted student marks records, creates or updates Student and StudentMark records,
        applies criteria, and stores segregation status.
        """
        processed_students = 0
        total_evaluations = 0

        # Ensure all detected subjects exist in database
        subject_cache: Dict[str, Subject] = {}
        all_subjects_in_records = set()
        for r in records:
            marks_dict = r.get("marks", {})
            for sub_code in marks_dict.keys():
                all_subjects_in_records.add(sub_code.strip().upper())

        for sub_code in all_subjects_in_records:
            sub = db.query(Subject).filter(Subject.code == sub_code).first()
            if not sub:
                sub = Subject(
                    code=sub_code,
                    name=sub_code,
                    department="Computer Science",
                    semester=5
                )
                db.add(sub)
                db.flush()
            subject_cache[sub_code] = sub

            # Update or create criteria
            min_c = criteria_map.get(sub_code, 20.0)
            crit = db.query(EligibilityCriteria).filter(
                EligibilityCriteria.subject_id == sub.id,
                EligibilityCriteria.semester == sub.semester
            ).first()
            if not crit:
                crit = EligibilityCriteria(
                    subject_id=sub.id,
                    semester=sub.semester,
                    min_marks=min_c,
                    max_marks=50.0
                )
                db.add(crit)
            else:
                crit.min_marks = min_c
            db.flush()

        from app.models.models import User
        from app.core.security import get_password_hash

        for r in records:
            usn = r.get("usn", "").strip().upper()
            name = r.get("name", "").strip()
            dept = r.get("department", "Computer Science")
            sem = r.get("semester", 5)
            marks_dict = r.get("marks", {})

            if not usn:
                continue

            # Find or create student & user account
            student = db.query(Student).filter(Student.usn == usn).first()
            if not student:
                # Create user account for student with default password = USN (or usn@123)
                default_password = f"{usn.lower()}@123"
                user = db.query(User).filter(User.username == usn).first()
                if not user:
                    user = User(
                        username=usn,
                        email=f"{usn.lower()}@university.edu",
                        hashed_password=get_password_hash(default_password),
                        role="STUDENT",
                        is_active=True
                    )
                    db.add(user)
                    db.flush()

                student = Student(
                    user_id=user.id,
                    usn=usn,
                    name=name,
                    department=dept,
                    semester=sem,
                    email=user.email
                )
                db.add(student)
                db.flush()
                processed_students += 1
            else:
                # Update student name/dept if available
                if name:
                    student.name = name
                student.department = dept
                student.semester = sem

            # Save / update marks
            for sub_code, marks_val in marks_dict.items():
                sub = subject_cache.get(sub_code.strip().upper())
                if not sub:
                    continue

                min_req = criteria_map.get(sub_code.strip().upper(), 20.0)
                status = MarksAnalyzerService.calculate_status(float(marks_val), min_req)

                mark_rec = db.query(StudentMark).filter(
                    StudentMark.student_id == student.id,
                    StudentMark.subject_id == sub.id
                ).first()

                if not mark_rec:
                    mark_rec = StudentMark(
                        marksheet_id=marksheet_id,
                        student_id=student.id,
                        subject_id=sub.id,
                        marks_obtained=float(marks_val),
                        max_marks=50.0,
                        status=status
                    )
                    db.add(mark_rec)
                else:
                    mark_rec.marksheet_id = marksheet_id
                    mark_rec.marks_obtained = float(marks_val)
                    mark_rec.status = status

                total_evaluations += 1

        db.commit()
        return {
            "processed_students": processed_students,
            "total_evaluations": total_evaluations
        }

    @staticmethod
    def get_subject_remedial_lists(db: Session, semester: int = 5) -> List[SubjectRemedialList]:
        subjects = db.query(Subject).filter(Subject.semester == semester).all()
        result: List[SubjectRemedialList] = []

        for sub in subjects:
            crit = db.query(EligibilityCriteria).filter(
                EligibilityCriteria.subject_id == sub.id,
                EligibilityCriteria.semester == semester
            ).first()
            min_marks = crit.min_marks if crit else 20.0

            remedial_marks = db.query(StudentMark).join(Student).filter(
                StudentMark.subject_id == sub.id,
                StudentMark.status == "REMEDIAL REQUIRED"
            ).order_by(StudentMark.marks_obtained.asc()).all()

            student_entries = []
            for m in remedial_marks:
                student = m.student
                deficit = round(max(0.0, min_marks - m.marks_obtained), 2)
                student_entries.append(SubjectRemedialStudent(
                    student_id=student.id,
                    usn=student.usn,
                    name=student.name,
                    department=student.department,
                    semester=student.semester,
                    marks_obtained=m.marks_obtained,
                    min_criteria=min_marks,
                    deficit=deficit
                ))

            result.append(SubjectRemedialList(
                subject_code=sub.code,
                subject_name=sub.name,
                min_criteria=min_marks,
                total_remedial_students=len(student_entries),
                students=student_entries
            ))

        return result

    @staticmethod
    def get_student_report(db: Session, student_id: int) -> StudentMarksResponse:
        student = db.query(Student).filter(Student.id == student_id).first()
        if not student:
            raise ValueError("Student not found")

        marks = db.query(StudentMark).join(Subject).filter(
            StudentMark.student_id == student.id
        ).all()

        mark_details: List[StudentSubjectMarkDetail] = []
        eligible_count = 0
        remedial_count = 0

        for m in marks:
            crit = db.query(EligibilityCriteria).filter(
                EligibilityCriteria.subject_id == m.subject_id,
                EligibilityCriteria.semester == student.semester
            ).first()
            min_c = crit.min_marks if crit else 20.0

            if m.status == "ELIGIBLE":
                eligible_count += 1
            else:
                remedial_count += 1

            mark_details.append(StudentSubjectMarkDetail(
                subject_code=m.subject.code,
                subject_name=m.subject.name,
                marks_obtained=m.marks_obtained,
                max_marks=m.max_marks,
                min_criteria=min_c,
                status=m.status
            ))

        return StudentMarksResponse(
            student_id=student.id,
            usn=student.usn,
            name=student.name,
            department=student.department,
            semester=student.semester,
            marks=mark_details,
            total_subjects=len(mark_details),
            eligible_count=eligible_count,
            remedial_count=remedial_count,
            is_fully_eligible=(remedial_count == 0 and len(mark_details) > 0)
        )

    @staticmethod
    def get_dashboard_stats(db: Session, semester: int = 5) -> TeacherDashboardStats:
        students = db.query(Student).filter(Student.semester == semester).all()
        total_students = len(students)

        # A student is remedial if they have at least one REMEDIAL REQUIRED mark
        remedial_student_ids = db.query(StudentMark.student_id).filter(
            StudentMark.status == "REMEDIAL REQUIRED"
        ).distinct().all()
        remedial_count = len(remedial_student_ids)
        eligible_students = max(0, total_students - remedial_count)

        subjects = db.query(Subject).filter(Subject.semester == semester).all()
        subject_breakdown = []

        for sub in subjects:
            crit = db.query(EligibilityCriteria).filter(
                EligibilityCriteria.subject_id == sub.id,
                EligibilityCriteria.semester == semester
            ).first()
            min_c = crit.min_marks if crit else 20.0

            total_evaluated = db.query(StudentMark).filter(StudentMark.subject_id == sub.id).count()
            rem_count = db.query(StudentMark).filter(
                StudentMark.subject_id == sub.id,
                StudentMark.status == "REMEDIAL REQUIRED"
            ).count()
            pass_count = max(0, total_evaluated - rem_count)

            subject_breakdown.append({
                "subject_code": sub.code,
                "subject_name": sub.name,
                "min_criteria": min_c,
                "total_students": total_evaluated,
                "remedial_count": rem_count,
                "eligible_count": pass_count,
                "remedial_percentage": round((rem_count / total_evaluated * 100) if total_evaluated > 0 else 0, 1)
            })

        recent_uploads_q = db.query(MarksheetUpload).order_by(MarksheetUpload.upload_date.desc()).limit(5).all()
        recent_uploads = [{
            "id": u.id,
            "filename": u.filename,
            "file_type": u.file_type,
            "upload_date": u.upload_date.strftime("%Y-%m-%d %H:%M"),
            "total_records": u.total_records,
            "status": u.status
        } for u in recent_uploads_q]

        return TeacherDashboardStats(
            total_students=total_students,
            eligible_students=eligible_students,
            remedial_students=remedial_count,
            total_subjects=len(subjects),
            subject_breakdown=subject_breakdown,
            recent_uploads=recent_uploads
        )
