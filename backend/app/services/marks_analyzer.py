from typing import List, Dict, Any, Tuple, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.models.models import (
    User, Student, Teacher, Subject, StudentMark,
    EligibilityCriteria, RemedialClass, MarksheetUpload, MarksheetRecord
)
from app.core.security import get_password_hash, generate_temporary_password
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
        default_max_marks: Optional[float] = None,
        auto_commit: bool = True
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
        provisioned_accounts: List[Dict[str, Any]] = []

        # Save student profiles and marks
        for usn, s_info in student_data_map.items():
            name = s_info["name"] if s_info["name"] else f"Student {usn}"
            dept = s_info["department"]
            sem = s_info["semester"]

            student, cred = MarksAnalyzerService._ensure_student_account(
                db=db, usn=usn, name=name, department=dept, semester=sem
            )
            if cred is not None:
                provisioned_accounts.append(cred)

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
                effective_min = MarksAnalyzerService.get_effective_min_criteria(min_req, actual_max, crit_max)
                status = MarksAnalyzerService.calculate_status(mark_val, effective_min)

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

                if marksheet_id is not None:
                    batch_rec = db.query(MarksheetRecord).filter(
                        MarksheetRecord.marksheet_id == marksheet_id,
                        MarksheetRecord.student_id == student.id,
                        MarksheetRecord.subject_id == sub.id
                    ).first()
                    if not batch_rec:
                        batch_rec = MarksheetRecord(
                            marksheet_id=marksheet_id,
                            student_id=student.id,
                            subject_id=sub.id,
                            marks_obtained=mark_val,
                            max_marks=actual_max,
                            min_criteria=effective_min,
                            status=status
                        )
                        db.add(batch_rec)
                    else:
                        batch_rec.marks_obtained = mark_val
                        batch_rec.max_marks = actual_max
                        batch_rec.min_criteria = effective_min
                        batch_rec.status = status

                total_evaluations += 1

        if auto_commit:
            db.commit()
        else:
            db.flush()
        return {
            "processed_students": processed_students,
            "total_evaluations": total_evaluations,
            "provisioned_accounts": provisioned_accounts
        }

    @staticmethod
    def _ensure_student_account(
        db: Session,
        usn: str,
        name: str,
        department: str,
        semester: int
    ) -> Tuple[Student, Optional[Dict[str, Any]]]:
        """
        Ensure a Student record and linked STUDENT User account exist for the USN.
        Generates a secure unique temporary password ONLY when creating a new login account,
        never overwriting existing accounts or passwords.
        """
        student = db.query(Student).filter(func.upper(Student.usn) == usn.upper()).first()
        provisioned_cred: Optional[Dict[str, Any]] = None

        if not student:
            user = db.query(User).filter(func.upper(User.username) == usn.upper()).first()
            if user:
                if user.role != "STUDENT":
                    raise ValueError(
                        f"Cannot provision student account for USN '{usn}': username belongs to a non-student account."
                    )
            else:
                candidate_email = f"{usn.lower()}@university.edu"
                email_taken = db.query(User.id).filter(func.lower(User.email) == candidate_email).first() is not None
                safe_email = None if email_taken else candidate_email

                temp_password = generate_temporary_password()
                user = User(
                    username=usn,
                    email=safe_email,
                    hashed_password=get_password_hash(temp_password),
                    role="STUDENT",
                    is_active=True,
                    must_change_password=True
                )
                db.add(user)
                db.flush()

                provisioned_cred = {
                    "student_id": 0,  # populated right after student flush
                    "usn": usn,
                    "name": name,
                    "username": user.username,
                    "temporary_password": temp_password,
                    "must_change_password": True
                }

            student = Student(
                user_id=user.id,
                usn=usn,
                name=name,
                department=department,
                semester=semester,
                email=user.email
            )
            db.add(student)
            db.flush()

            if provisioned_cred is not None:
                provisioned_cred["student_id"] = student.id
        else:
            if name:
                student.name = name
            student.department = department
            student.semester = semester

            if not student.user:
                candidate_email = f"{usn.lower()}@university.edu"
                email_taken = db.query(User.id).filter(func.lower(User.email) == candidate_email).first() is not None
                safe_email = None if email_taken else candidate_email

                temp_password = generate_temporary_password()
                user = User(
                    username=usn,
                    email=safe_email,
                    hashed_password=get_password_hash(temp_password),
                    role="STUDENT",
                    is_active=True,
                    must_change_password=True
                )
                db.add(user)
                db.flush()
                student.user_id = user.id
                provisioned_cred = {
                    "student_id": student.id,
                    "usn": student.usn,
                    "name": student.name,
                    "username": user.username,
                    "temporary_password": temp_password,
                    "must_change_password": True
                }

        return student, provisioned_cred

    @staticmethod
    def get_latest_completed_upload(db: Session, upload_id: Optional[int] = None) -> Optional[MarksheetUpload]:
        if upload_id is not None:
            return db.query(MarksheetUpload).filter(MarksheetUpload.id == upload_id).first()
        return db.query(MarksheetUpload).filter(
            MarksheetUpload.status == "COMPLETED"
        ).order_by(MarksheetUpload.upload_date.desc(), MarksheetUpload.id.desc()).first()

    @staticmethod
    def get_upload_batch_records(
        db: Session,
        upload_id: int,
        semester: Optional[int] = None,
        student_id: Optional[int] = None
    ) -> List[Any]:
        """
        Return immutable MarksheetRecord rows for a given upload batch, or fall back to
        StudentMark rows tagged with that marksheet_id for legacy uploads.
        """
        has_batch_records = db.query(MarksheetRecord.id).filter(
            MarksheetRecord.marksheet_id == upload_id
        ).first() is not None

        if has_batch_records:
            q = db.query(MarksheetRecord).join(Student).join(Subject).filter(
                MarksheetRecord.marksheet_id == upload_id
            )
            if semester is not None:
                q = q.filter(Student.semester == semester)
            if student_id is not None:
                q = q.filter(MarksheetRecord.student_id == student_id)
            return q.order_by(MarksheetRecord.id.asc()).all()

        # Fallback for legacy uploads recorded before marksheet_records table existed
        legacy_q = db.query(StudentMark).join(Student).join(Subject).filter(
            StudentMark.marksheet_id == upload_id
        )
        if semester is not None:
            legacy_q = legacy_q.filter(Student.semester == semester)
        if student_id is not None:
            legacy_q = legacy_q.filter(StudentMark.student_id == student_id)
        return legacy_q.order_by(StudentMark.id.asc()).all()

    @staticmethod
    def _resolve_batch_row_metrics(db: Session, row: Any, semester: int) -> Tuple[float, float, str]:
        """Extract (max_marks, effective_min_criteria, status) uniformly for MarksheetRecord or StudentMark."""
        if isinstance(row, MarksheetRecord):
            actual_max = row.max_marks if row.max_marks and row.max_marks > 0 else 100.0
            return actual_max, row.min_criteria, row.status

        crit = db.query(EligibilityCriteria).filter(
            EligibilityCriteria.subject_id == row.subject_id,
            EligibilityCriteria.semester == semester
        ).first()
        min_c = crit.min_marks if crit else 40.0
        crit_max = crit.max_marks if crit and crit.max_marks > 0 else None
        actual_max = row.max_marks if row.max_marks and row.max_marks > 0 else (crit_max or 100.0)
        eff_min = MarksAnalyzerService.get_effective_min_criteria(min_c, actual_max, crit_max)
        status = MarksAnalyzerService.calculate_status(row.marks_obtained, eff_min)
        return actual_max, eff_min, status

    @staticmethod
    def get_subject_remedial_lists(
        db: Session,
        semester: int = 5,
        upload_id: Optional[int] = None
    ) -> List[SubjectRemedialList]:
        active_upload = MarksAnalyzerService.get_latest_completed_upload(db, upload_id=upload_id)

        if active_upload is not None:
            batch_rows = MarksAnalyzerService.get_upload_batch_records(
                db, active_upload.id, semester=semester
            )
            grouped_by_subject: Dict[int, Dict[str, Any]] = {}
            for r in batch_rows:
                sub = r.subject
                if sub.id not in grouped_by_subject:
                    grouped_by_subject[sub.id] = {
                        "subject": sub,
                        "rows": []
                    }
                grouped_by_subject[sub.id]["rows"].append(r)

            result: List[SubjectRemedialList] = []
            for entry in grouped_by_subject.values():
                sub = entry["subject"]
                rows = entry["rows"]

                first_max, first_min, _ = MarksAnalyzerService._resolve_batch_row_metrics(db, rows[0], semester)
                student_entries = []
                for r in sorted(rows, key=lambda x: x.marks_obtained):
                    actual_max, eff_min, status = MarksAnalyzerService._resolve_batch_row_metrics(db, r, semester)
                    if status != "REMEDIAL REQUIRED":
                        continue
                    student = r.student
                    deficit = round(max(0.0, eff_min - r.marks_obtained), 2)
                    student_entries.append(SubjectRemedialStudent(
                        student_id=student.id,
                        usn=student.usn,
                        name=student.name,
                        department=student.department,
                        semester=student.semester,
                        marks_obtained=r.marks_obtained,
                        max_marks=actual_max,
                        min_criteria=eff_min,
                        deficit=deficit
                    ))

                result.append(SubjectRemedialList(
                    subject_code=sub.code,
                    subject_name=sub.name,
                    min_criteria=first_min,
                    max_marks=first_max,
                    total_remedial_students=len(student_entries),
                    students=student_entries
                ))
            return result

        # Fallback when no confirmed MarksheetUpload exists (e.g., seeded demo DB)
        subjects = db.query(Subject).filter(Subject.semester == semester).all()
        result = []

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
    def get_student_report(
        db: Session,
        student_id: int,
        upload_id: Optional[int] = None
    ) -> StudentMarksResponse:
        student = db.query(Student).filter(Student.id == student_id).first()
        if not student:
            raise ValueError("Student not found")

        active_upload = MarksAnalyzerService.get_latest_completed_upload(db, upload_id=upload_id)
        mark_details: List[StudentSubjectMarkDetail] = []
        eligible_count = 0
        remedial_count = 0

        if active_upload is not None:
            batch_rows = MarksAnalyzerService.get_upload_batch_records(
                db, active_upload.id, student_id=student.id
            )

            if not batch_rows and upload_id is None:
                # If student was not in the global latest upload, find their own most recent upload
                # across both MarksheetRecord and legacy StudentMark.marksheet_id without mixing batches.
                latest_rec_upload = db.query(MarksheetUpload).join(MarksheetRecord).filter(
                    MarksheetRecord.student_id == student.id,
                    MarksheetUpload.status == "COMPLETED"
                ).order_by(MarksheetUpload.upload_date.desc(), MarksheetUpload.id.desc()).first()

                latest_legacy_upload = db.query(MarksheetUpload).join(StudentMark).filter(
                    StudentMark.student_id == student.id,
                    MarksheetUpload.status == "COMPLETED"
                ).order_by(MarksheetUpload.upload_date.desc(), MarksheetUpload.id.desc()).first()

                candidates = [u for u in (latest_rec_upload, latest_legacy_upload) if u is not None]
                if candidates:
                    chosen_upload = max(candidates, key=lambda u: (u.upload_date, u.id))
                    batch_rows = MarksAnalyzerService.get_upload_batch_records(
                        db, chosen_upload.id, student_id=student.id
                    )

            for r in batch_rows:
                actual_max, effective_min, status = MarksAnalyzerService._resolve_batch_row_metrics(
                    db, r, student.semester
                )
                if r.status != status:
                    r.status = status

                if status == "ELIGIBLE":
                    eligible_count += 1
                else:
                    remedial_count += 1

                mark_details.append(StudentSubjectMarkDetail(
                    subject_code=r.subject.code,
                    subject_name=r.subject.name,
                    marks_obtained=r.marks_obtained,
                    max_marks=actual_max,
                    min_criteria=effective_min,
                    status=status
                ))
            db.commit()
        else:
            # Fallback when no confirmed MarksheetUpload exists (e.g., seeded demo DB)
            marks = db.query(StudentMark).join(Subject).filter(
                StudentMark.student_id == student.id
            ).all()

            for m in marks:
                actual_max, effective_min, status = MarksAnalyzerService._resolve_batch_row_metrics(
                    db, m, student.semester
                )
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
    def get_dashboard_stats(
        db: Session,
        semester: int = 5,
        upload_id: Optional[int] = None
    ) -> TeacherDashboardStats:
        active_upload = MarksAnalyzerService.get_latest_completed_upload(db, upload_id=upload_id)
        subject_breakdown = []

        if active_upload is not None:
            batch_rows = MarksAnalyzerService.get_upload_batch_records(
                db, active_upload.id, semester=semester
            )
            student_ids = set()
            remedial_student_ids = set()
            by_subject: Dict[int, Dict[str, Any]] = {}

            for r in batch_rows:
                student_ids.add(r.student_id)
                _, eff_min, status = MarksAnalyzerService._resolve_batch_row_metrics(db, r, semester)
                if status == "REMEDIAL REQUIRED":
                    remedial_student_ids.add(r.student_id)

                sub = r.subject
                if sub.id not in by_subject:
                    by_subject[sub.id] = {
                        "subject": sub,
                        "min_criteria": eff_min,
                        "total": 0,
                        "remedial": 0
                    }
                by_subject[sub.id]["total"] += 1
                if status == "REMEDIAL REQUIRED":
                    by_subject[sub.id]["remedial"] += 1

            total_students = len(student_ids)
            remedial_count = len(remedial_student_ids)
            eligible_students = max(0, total_students - remedial_count)
            total_subjects = len(by_subject)

            for item in by_subject.values():
                sub = item["subject"]
                tot = item["total"]
                rem = item["remedial"]
                subject_breakdown.append({
                    "subject_code": sub.code,
                    "subject_name": sub.name,
                    "min_criteria": item["min_criteria"],
                    "total_students": tot,
                    "remedial_count": rem,
                    "eligible_count": max(0, tot - rem),
                    "remedial_percentage": round((rem / tot * 100) if tot > 0 else 0, 1)
                })
        else:
            students = db.query(Student).filter(Student.semester == semester).all()
            total_students = len(students)

            remedial_student_ids = db.query(StudentMark.student_id).filter(
                StudentMark.status == "REMEDIAL REQUIRED"
            ).distinct().all()
            remedial_count = len(remedial_student_ids)
            eligible_students = max(0, total_students - remedial_count)

            subjects = db.query(Subject).filter(Subject.semester == semester).all()
            total_subjects = len(subjects)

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

        recent_uploads_q = db.query(MarksheetUpload).order_by(
            MarksheetUpload.upload_date.desc(), MarksheetUpload.id.desc()
        ).limit(5).all()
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
            total_subjects=total_subjects,
            subject_breakdown=subject_breakdown,
            recent_uploads=recent_uploads
        )
