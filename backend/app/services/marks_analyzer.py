from typing import List, Dict, Any, Tuple, Optional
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
    def get_effective_min_criteria(
        min_criteria: float,
        student_max_marks: Optional[float] = None,
        criteria_max_marks: Optional[float] = None
    ) -> float:
        """
        Return the passing threshold aligned to the student's actual exam max marks.
        When student_max_marks matches criteria_max_marks (or scale info is omitted),
        returns min_criteria unchanged; if scales differ, scales proportionally.
        """
        if (
            student_max_marks is not None
            and criteria_max_marks is not None
            and student_max_marks > 0
            and criteria_max_marks > 0
            and student_max_marks != criteria_max_marks
        ):
            return round((min_criteria / criteria_max_marks) * student_max_marks, 2)
        return min_criteria

    @staticmethod
    def calculate_status(
        marks_obtained: float,
        min_criteria: float,
        student_max_marks: Optional[float] = None,
        criteria_max_marks: Optional[float] = None
    ) -> str:
        effective_min = MarksAnalyzerService.get_effective_min_criteria(
            min_criteria, student_max_marks, criteria_max_marks
        )
        if marks_obtained >= effective_min:
            return "ELIGIBLE"
        else:
            return "REMEDIAL REQUIRED"

    @staticmethod
    def evaluate_and_save_marks(
        db: Session,
        records: List[Dict[str, Any]],
        criteria_map: Dict[str, float],
        marksheet_id: Optional[int] = None,
        max_marks_map: Optional[Dict[str, float]] = None,
        default_max_marks: Optional[float] = None
    ) -> Dict[str, Any]:
        """
        Processes extracted student marks records.
        Groups by unique student USN.
        Supports both row-level format (subject + marks) and dict-level format (marks: {sub: mark}).
        Retains actual maximum marks per exam/subject and validates marks and thresholds.
        Evaluates status: marks >= effective_min_criteria ? ELIGIBLE : REMEDIAL REQUIRED.
        """
        max_marks_map = max_marks_map or {}
        # Group records by unique USN
        student_data_map: Dict[str, Dict[str, Any]] = {}
        all_subjects_set = set()
        record_max_by_subject: Dict[str, float] = {}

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

            raw_rec_max = r.get("max_marks")
            rec_max_val: Optional[float] = None
            if raw_rec_max is not None:
                try:
                    rec_max_val = float(raw_rec_max)
                except (ValueError, TypeError):
                    rec_max_val = None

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
                if rec_max_val is not None and rec_max_val > 0 and sub_name not in record_max_by_subject:
                    record_max_by_subject[sub_name] = rec_max_val
                student_data_map[usn]["marks_entries"].append((sub_name, mark_val, rec_max_val))

            # 2. Dict-based (marks: {sub: mark})
            elif isinstance(r.get("marks"), dict):
                for sub_k, mark_v in r["marks"].items():
                    sub_name = str(sub_k).strip()
                    try:
                        mark_val = float(mark_v)
                    except (ValueError, TypeError):
                        mark_val = 0.0
                    all_subjects_set.add(sub_name)
                    if rec_max_val is not None and rec_max_val > 0 and sub_name not in record_max_by_subject:
                        record_max_by_subject[sub_name] = rec_max_val
                    student_data_map[usn]["marks_entries"].append((sub_name, mark_val, rec_max_val))

        # Ensure all detected subjects exist in database and update criteria
        subject_cache: Dict[str, Subject] = {}
        subject_max_cache: Dict[str, float] = {}
        subject_min_cache: Dict[str, float] = {}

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

            crit = db.query(EligibilityCriteria).filter(
                EligibilityCriteria.subject_id == sub.id,
                EligibilityCriteria.semester == sub.semester
            ).first()

            # Resolve maximum marks for this subject cleanly without hardcoding 50 or 100
            if sub_name in max_marks_map and max_marks_map[sub_name] is not None:
                max_c = float(max_marks_map[sub_name])
            elif sub_name in record_max_by_subject:
                max_c = float(record_max_by_subject[sub_name])
            elif default_max_marks is not None and default_max_marks > 0:
                max_c = float(default_max_marks)
            elif crit and crit.max_marks and crit.max_marks > 0:
                max_c = float(crit.max_marks)
            else:
                max_c = 100.0

            if max_c <= 0:
                raise ValueError(f"Maximum marks for subject '{sub_name}' must be greater than 0.")

            min_c = float(criteria_map[sub_name]) if sub_name in criteria_map else (
                float(crit.min_marks) if crit else round(max_c * 0.4, 2)
            )

            if min_c < 0 or min_c > max_c:
                raise ValueError(
                    f"Passing threshold ({min_c}) for subject '{sub_name}' must be between 0 and {max_c}."
                )

            if not crit:
                crit = EligibilityCriteria(
                    subject_id=sub.id,
                    semester=sub.semester,
                    min_marks=min_c,
                    max_marks=max_c
                )
                db.add(crit)
            else:
                crit.min_marks = min_c
                crit.max_marks = max_c
            db.flush()

            subject_max_cache[sub_name] = max_c
            subject_min_cache[sub_name] = min_c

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
            for sub_name, mark_val, entry_max_marks in s_info["marks_entries"]:
                sub = subject_cache.get(sub_name)
                if not sub:
                    continue

                crit_max = subject_max_cache[sub_name]
                if sub_name in max_marks_map and max_marks_map[sub_name] is not None:
                    actual_max = float(max_marks_map[sub_name])
                elif entry_max_marks is not None and entry_max_marks > 0:
                    actual_max = float(entry_max_marks)
                else:
                    actual_max = crit_max

                if mark_val < 0 or mark_val > actual_max:
                    raise ValueError(
                        f"Marks ({mark_val}) for USN '{usn}' in '{sub_name}' must be between 0 and {actual_max}."
                    )

                min_req = subject_min_cache[sub_name]
                status = MarksAnalyzerService.calculate_status(mark_val, min_req, actual_max, crit_max)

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
                        max_marks=actual_max,
                        status=status
                    )
                    db.add(mark_rec)
                else:
                    mark_rec.marksheet_id = marksheet_id
                    mark_rec.marks_obtained = mark_val
                    mark_rec.max_marks = actual_max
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
            min_marks = crit.min_marks if crit else 40.0
            crit_max = crit.max_marks if crit and crit.max_marks > 0 else 100.0

            remedial_marks = db.query(StudentMark).join(Student).filter(
                StudentMark.subject_id == sub.id,
                StudentMark.status == "REMEDIAL REQUIRED"
            ).order_by(StudentMark.marks_obtained.asc()).all()

            student_entries = []
            for m in remedial_marks:
                student = m.student
                actual_max = m.max_marks if m.max_marks and m.max_marks > 0 else crit_max
                effective_min = MarksAnalyzerService.get_effective_min_criteria(min_marks, actual_max, crit_max)
                deficit = round(max(0.0, effective_min - m.marks_obtained), 2)
                student_entries.append(SubjectRemedialStudent(
                    student_id=student.id,
                    usn=student.usn,
                    name=student.name,
                    department=student.department,
                    semester=student.semester,
                    marks_obtained=m.marks_obtained,
                    max_marks=actual_max,
                    min_criteria=effective_min,
                    deficit=deficit
                ))

            result.append(SubjectRemedialList(
                subject_code=sub.code,
                subject_name=sub.name,
                min_criteria=min_marks,
                max_marks=crit_max,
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
            crit_max = crit.max_marks if crit and crit.max_marks > 0 else None
            actual_max = m.max_marks if m.max_marks and m.max_marks > 0 else (crit_max or 100.0)
            effective_min = MarksAnalyzerService.get_effective_min_criteria(min_c, actual_max, crit_max)

            status = MarksAnalyzerService.calculate_status(m.marks_obtained, effective_min)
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
                max_marks=actual_max,
                min_criteria=effective_min,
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
