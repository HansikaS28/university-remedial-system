from typing import List, Dict, Any, Tuple
from sqlalchemy.orm import Session
from app.models.models import User, Student, Teacher, Subject, StudentMark, EligibilityCriteria, RemedialClass, MarksheetUpload
from app.core.security import get_password_hash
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
        Processes extracted student marks records.
        Groups by unique student USN.
        Supports both row-level format (subject + marks) and dict-level format (marks: {sub: mark}).
        Evaluates status: marks >= min_criteria ? ELIGIBLE : REMEDIAL REQUIRED.
        """
        # Group records by unique USN
        student_data_map: Dict[str, Dict[str, Any]] = {}
        all_subjects_set = set()

        for r in records:
            usn = r.get("usn", "").strip().upper()
            if not usn or usn.startswith("UNKNOWN"):
                continue

            name = r.get("name", "").strip()
            dept = r.get("department", "Computer Science")
            try:
                sem = int(r.get("semester", 5))
            except Exception:
                sem = 5

            if usn not in student_data_map:
                student_data_map[usn] = {
                    "name": name,
                    "department": dept,
                    "semester": sem,
                    "marks_entries": []
                }
            elif name and not student_data_map[usn]["name"]:
                student_data_map[usn]["name"] = name

            # 1. Row-based (subject + marks)
            if "subject" in r and r.get("subject"):
                sub_name = str(r["subject"]).strip()
                try:
                    mark_val = float(r.get("marks", 0.0))
                except (ValueError, TypeError):
                    mark_val = 0.0
                all_subjects_set.add(sub_name)
                student_data_map[usn]["marks_entries"].append((sub_name, mark_val))

            # 2. Dict-based (marks: {sub: mark})
            elif isinstance(r.get("marks"), dict):
                for sub_k, mark_v in r["marks"].items():
                    sub_name = str(sub_k).strip()
                    try:
                        mark_val = float(mark_v)
                    except (ValueError, TypeError):
                        mark_val = 0.0
                    all_subjects_set.add(sub_name)
                    student_data_map[usn]["marks_entries"].append((sub_name, mark_val))

        # Ensure all detected subjects exist in database and update criteria
        subject_cache: Dict[str, Subject] = {}
        for sub_name in all_subjects_set:
            sub = db.query(Subject).filter(
                (Subject.code == sub_name) | (Subject.name == sub_name)
            ).first()

            if not sub:
                sub = Subject(
                    code=sub_name,
                    name=sub_name,
                    department="Computer Science",
                    semester=5
                )
                db.add(sub)
                db.flush()
            subject_cache[sub_name] = sub

            # Criteria: default 40.0 if not provided
            min_c = criteria_map.get(sub_name, 40.0)
            crit = db.query(EligibilityCriteria).filter(
                EligibilityCriteria.subject_id == sub.id,
                EligibilityCriteria.semester == sub.semester
            ).first()

            if not crit:
                crit = EligibilityCriteria(
                    subject_id=sub.id,
                    semester=sub.semester,
                    min_marks=min_c,
                    max_marks=100.0
                )
                db.add(crit)
            else:
                crit.min_marks = min_c
                crit.max_marks = 100.0
            db.flush()

        processed_students = 0
        total_evaluations = 0

        # Save student profiles and marks
        for usn, s_info in student_data_map.items():
            name = s_info["name"] if s_info["name"] else f"Student {usn}"
            dept = s_info["department"]
            sem = s_info["semester"]

            student = db.query(Student).filter(Student.usn == usn).first()
            if not student:
                user = db.query(User).filter(User.username == usn).first()
                if not user:
                    user = User(
                        username=usn,
                        email=f"{usn.lower()}@university.edu",
                        hashed_password=get_password_hash(f"{usn.lower()}@123"),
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
            else:
                if name:
                    student.name = name
                student.department = dept
                student.semester = sem

            processed_students += 1

            # Save / update marks for this student
            for sub_name, mark_val in s_info["marks_entries"]:
                sub = subject_cache.get(sub_name)
                if not sub:
                    continue

                min_req = criteria_map.get(sub_name, 40.0)
                status = MarksAnalyzerService.calculate_status(mark_val, min_req)

                mark_rec = db.query(StudentMark).filter(
                    StudentMark.student_id == student.id,
                    StudentMark.subject_id == sub.id
                ).first()

                if not mark_rec:
                    mark_rec = StudentMark(
                        marksheet_id=marksheet_id,
                        student_id=student.id,
                        subject_id=sub.id,
                        marks_obtained=mark_val,
                        max_marks=100.0,
                        status=status
                    )
                    db.add(mark_rec)
                else:
                    mark_rec.marksheet_id = marksheet_id
                    mark_rec.marks_obtained = mark_val
                    mark_rec.max_marks = 100.0
                    mark_rec.status = status

                total_evaluations += 1

        db.commit()
        return {
            "processed_students": processed_students, # 5 unique students
            "total_evaluations": total_evaluations      # 15 subject records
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
            min_marks = crit.min_marks if crit else 40.0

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
                    max_marks=m.max_marks,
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
            min_c = crit.min_marks if crit else 40.0
            status = MarksAnalyzerService.calculate_status(m.marks_obtained, min_c)
            if m.status != status:
                m.status = status

            if status == "ELIGIBLE":
                eligible_count += 1
            else:
                remedial_count += 1

            mark_details.append(StudentSubjectMarkDetail(
                subject_code=m.subject.code,
                subject_name=m.subject.name,
                marks_obtained=m.marks_obtained,
                max_marks=m.max_marks,
                min_criteria=min_c,
                status=status
            ))

        db.commit()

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
            min_c = crit.min_marks if crit else 40.0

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
