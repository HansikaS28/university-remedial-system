from datetime import datetime
from typing import List, Dict, Any, Tuple, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.models.models import (
    User, Student, Teacher, Subject, StudentMark,
    EligibilityCriteria, RemedialClass, RemedialEnrollment, MarksheetUpload, MarksheetRecord
)
from app.core.security import get_password_hash, generate_temporary_password
from app.schemas.schemas import (
    StudentMarksResponse,
    StudentSubjectMarkDetail,
    SubjectRemedialList,
    SubjectRemedialStudent,
    TeacherDashboardStats,
    ConsolidatedRemedialRecord,
    ConsolidatedRemedialResponse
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
    def get_day_of_week(session_date: Optional[str]) -> str:
        """Return day name (e.g. 'Saturday') for YYYY-MM-DD dates, or 'Not Assigned' when missing."""
        if not session_date or not str(session_date).strip():
            return "Not Assigned"
        try:
            return datetime.strptime(session_date.strip(), "%Y-%m-%d").strftime("%A")
        except Exception:
            return "-"

    @staticmethod
    def evaluate_and_save_marks(
        db: Session,
        records: List[Dict[str, Any]],
        criteria_map: Dict[str, float],
        marksheet_id: Optional[int] = None,
        max_marks_map: Optional[Dict[str, float]] = None,
        default_max_marks: Optional[float] = None,
        auto_commit: bool = True,
        teacher_id: Optional[int] = None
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

        resolved_teacher_id = teacher_id
        if resolved_teacher_id is None and marksheet_id is not None:
            upload_obj = db.query(MarksheetUpload).filter(MarksheetUpload.id == marksheet_id).first()
            if upload_obj:
                resolved_teacher_id = upload_obj.uploaded_by_teacher_id

        for sub_name in all_subjects_set:
            sub = db.query(Subject).filter(
                (Subject.code == sub_name) | (Subject.name == sub_name)
            ).first()

            if not sub:
                sub = Subject(
                    code=sub_name,
                    name=sub_name,
                    department="Computer Science",
                    semester=5,
                    teacher_id=resolved_teacher_id
                )
                db.add(sub)
                db.flush()
            elif sub.teacher_id is None and resolved_teacher_id is not None:
                sub.teacher_id = resolved_teacher_id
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
    def get_latest_completed_upload(
        db: Session,
        upload_id: Optional[int] = None,
        teacher_id: Optional[int] = None,
        allow_global_fallback: bool = True
    ) -> Optional[MarksheetUpload]:
        if upload_id is not None:
            q = db.query(MarksheetUpload).filter(MarksheetUpload.id == upload_id)
            if teacher_id is not None:
                q = q.filter(MarksheetUpload.uploaded_by_teacher_id == teacher_id)
            return q.first()

        if teacher_id is not None:
            teacher_upload = db.query(MarksheetUpload).filter(
                MarksheetUpload.status == "COMPLETED",
                MarksheetUpload.uploaded_by_teacher_id == teacher_id
            ).order_by(MarksheetUpload.upload_date.desc(), MarksheetUpload.id.desc()).first()
            if teacher_upload is not None or not allow_global_fallback:
                return teacher_upload

        return db.query(MarksheetUpload).filter(
            MarksheetUpload.status == "COMPLETED"
        ).order_by(MarksheetUpload.upload_date.desc(), MarksheetUpload.id.desc()).first()

    @staticmethod
    def _allow_legacy_fallback(
        db: Session,
        teacher_id: Optional[int],
        allow_global_fallback: bool
    ) -> bool:
        """
        Allow legacy demo/unscoped StudentMark fallback only when global scope or admin bootstrap
        is active and no completed MarksheetUpload exists anywhere in the database.
        """
        if not allow_global_fallback and teacher_id is not None:
            return False
        has_any_completed = db.query(MarksheetUpload.id).filter(
            MarksheetUpload.status == "COMPLETED"
        ).first() is not None
        return not has_any_completed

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
        upload_id: Optional[int] = None,
        teacher_id: Optional[int] = None,
        allow_global_fallback: bool = True
    ) -> List[SubjectRemedialList]:
        active_upload = MarksAnalyzerService.get_latest_completed_upload(
            db, upload_id=upload_id, teacher_id=teacher_id, allow_global_fallback=allow_global_fallback
        )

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

        if not MarksAnalyzerService._allow_legacy_fallback(db, teacher_id, allow_global_fallback):
            return []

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
    def get_teacher_students(
        db: Session,
        semester: int = 5,
        search: Optional[str] = None,
        subject: Optional[str] = None,
        status: Optional[str] = None,
        upload_id: Optional[int] = None,
        teacher_id: Optional[int] = None,
        allow_global_fallback: bool = True
    ) -> List[Dict[str, Any]]:
        active_upload = MarksAnalyzerService.get_latest_completed_upload(
            db, upload_id=upload_id, teacher_id=teacher_id, allow_global_fallback=allow_global_fallback
        )
        results: List[Dict[str, Any]] = []

        if active_upload is not None:
            batch_rows = MarksAnalyzerService.get_upload_batch_records(
                db, active_upload.id, semester=semester
            )
            search_lower = search.strip().lower() if search else None
            grouped_students: Dict[int, Dict[str, Any]] = {}

            for r in batch_rows:
                s = r.student
                if search_lower and (search_lower not in s.usn.lower() and search_lower not in s.name.lower()):
                    continue

                if s.id not in grouped_students:
                    grouped_students[s.id] = {"student": s, "marks": []}

                actual_max, effective_min, eval_status = MarksAnalyzerService._resolve_batch_row_metrics(
                    db, r, semester
                )
                grouped_students[s.id]["marks"].append({
                    "subject_code": r.subject.code,
                    "subject_name": r.subject.name,
                    "marks_obtained": r.marks_obtained,
                    "max_marks": actual_max,
                    "min_criteria": effective_min,
                    "status": eval_status
                })

            for entry in grouped_students.values():
                s = entry["student"]
                marks_list = entry["marks"]
                remedial_count = sum(1 for m in marks_list if m["status"] == "REMEDIAL REQUIRED")
                is_eligible = (remedial_count == 0 and len(marks_list) > 0)

                if subject:
                    sub_matches = any(
                        subject.lower() in m["subject_code"].lower() or subject.lower() in m["subject_name"].lower()
                        for m in marks_list
                    )
                    if not sub_matches:
                        continue

                if status:
                    status_upper = status.upper().strip()
                    if status_upper == "ELIGIBLE" and not is_eligible:
                        continue
                    elif status_upper == "REMEDIAL REQUIRED" and is_eligible:
                        continue

                results.append({
                    "id": s.id,
                    "usn": s.usn,
                    "name": s.name,
                    "department": s.department,
                    "semester": s.semester,
                    "has_account": bool(s.user),
                    "account_username": s.user.username if s.user else None,
                    "must_change_password": bool(s.user.must_change_password) if s.user else False,
                    "marks": marks_list,
                    "remedial_count": remedial_count,
                    "is_eligible": is_eligible
                })

            return results

        if not MarksAnalyzerService._allow_legacy_fallback(db, teacher_id, allow_global_fallback):
            return []

        # Fallback when no confirmed MarksheetUpload exists anywhere (seeded demo DB)
        query = db.query(Student).filter(Student.semester == semester)
        if search:
            search_term = f"%{search.strip()}%"
            query = query.filter((Student.usn.ilike(search_term)) | (Student.name.ilike(search_term)))

        students = query.all()
        criteria_list = db.query(EligibilityCriteria).filter(EligibilityCriteria.semester == semester).all()
        criteria_map = {c.subject_id: (c.min_marks, c.max_marks) for c in criteria_list}

        for s in students:
            marks_list = []
            for m in s.marks:
                min_c, crit_max = criteria_map.get(m.subject_id, (40.0, None))
                actual_max = m.max_marks if m.max_marks and m.max_marks > 0 else (crit_max or 100.0)
                effective_min = MarksAnalyzerService.get_effective_min_criteria(min_c, actual_max, crit_max)
                eval_status = MarksAnalyzerService.calculate_status(m.marks_obtained, effective_min)
                if m.status != eval_status:
                    m.status = eval_status

                marks_list.append({
                    "subject_code": m.subject.code,
                    "subject_name": m.subject.name,
                    "marks_obtained": m.marks_obtained,
                    "max_marks": actual_max,
                    "min_criteria": effective_min,
                    "status": eval_status
                })

            remedial_count = sum(1 for m in marks_list if m["status"] == "REMEDIAL REQUIRED")
            is_eligible = (remedial_count == 0 and len(marks_list) > 0)

            if subject:
                sub_matches = any(
                    subject.lower() in m["subject_code"].lower() or subject.lower() in m["subject_name"].lower()
                    for m in marks_list
                )
                if not sub_matches:
                    continue

            if status:
                status_upper = status.upper().strip()
                if status_upper == "ELIGIBLE" and not is_eligible:
                    continue
                elif status_upper == "REMEDIAL REQUIRED" and is_eligible:
                    continue

            results.append({
                "id": s.id,
                "usn": s.usn,
                "name": s.name,
                "department": s.department,
                "semester": s.semester,
                "has_account": bool(s.user),
                "account_username": s.user.username if s.user else None,
                "must_change_password": bool(s.user.must_change_password) if s.user else False,
                "marks": marks_list,
                "remedial_count": remedial_count,
                "is_eligible": is_eligible
            })

        db.commit()
        return results

    @staticmethod
    def get_dashboard_stats(
        db: Session,
        semester: int = 5,
        upload_id: Optional[int] = None,
        teacher_id: Optional[int] = None,
        allow_global_fallback: bool = True
    ) -> TeacherDashboardStats:
        active_upload = MarksAnalyzerService.get_latest_completed_upload(
            db, upload_id=upload_id, teacher_id=teacher_id, allow_global_fallback=allow_global_fallback
        )
        subject_breakdown = []
        total_students = 0
        remedial_count = 0
        eligible_students = 0
        total_subjects = 0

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
        elif MarksAnalyzerService._allow_legacy_fallback(db, teacher_id, allow_global_fallback):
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

        uploads_q = db.query(MarksheetUpload)
        if teacher_id is not None and not allow_global_fallback:
            uploads_q = uploads_q.filter(MarksheetUpload.uploaded_by_teacher_id == teacher_id)
        elif teacher_id is not None and db.query(MarksheetUpload.id).filter(MarksheetUpload.uploaded_by_teacher_id == teacher_id).first() is not None:
            uploads_q = uploads_q.filter(MarksheetUpload.uploaded_by_teacher_id == teacher_id)

        recent_uploads_q = uploads_q.order_by(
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

        classes_q = db.query(RemedialClass).join(Subject).filter(Subject.semester == semester)
        if teacher_id is not None:
            if allow_global_fallback:
                classes_q = classes_q.filter(
                    (RemedialClass.teacher_id == teacher_id) | (RemedialClass.teacher_id.is_(None))
                )
            else:
                classes_q = classes_q.filter(RemedialClass.teacher_id == teacher_id)

        assigned_classes = []
        for c in classes_q.order_by(RemedialClass.session_date.asc(), RemedialClass.start_time.asc()).all():
            enrolled_cnt = db.query(RemedialEnrollment).filter(
                RemedialEnrollment.remedial_class_id == c.id
            ).count()
            room_val = (c.classroom or "").strip() or "Not Assigned"
            assigned_classes.append({
                "id": c.id,
                "subject_id": c.subject_id,
                "subject_code": c.subject.code,
                "subject_name": c.subject.name,
                "teacher_id": c.teacher_id,
                "faculty_name": c.faculty_name,
                "session_date": c.session_date,
                "session_day": MarksAnalyzerService.get_day_of_week(c.session_date),
                "start_time": c.start_time,
                "end_time": c.end_time,
                "classroom": room_val,
                "room_number": room_val,
                "is_published": c.is_published,
                "enrolled_student_count": enrolled_cnt,
            })

        return TeacherDashboardStats(
            total_students=total_students,
            eligible_students=eligible_students,
            remedial_students=remedial_count,
            total_subjects=total_subjects,
            subject_breakdown=subject_breakdown,
            recent_uploads=recent_uploads,
            assigned_classes=assigned_classes,
        )

    @staticmethod
    def get_active_university_remedial_entries(
        db: Session,
        semester: Optional[int] = 5
    ) -> List[Dict[str, Any]]:
        """
        Combine active remedial (student, subject) records across every teacher's latest completed
        marksheet upload without dropping multiple remedial subjects per student.
        """
        completed_uploads = db.query(MarksheetUpload).filter(
            MarksheetUpload.status == "COMPLETED"
        ).order_by(MarksheetUpload.upload_date.desc(), MarksheetUpload.id.desc()).all()

        latest_per_teacher: Dict[Optional[int], MarksheetUpload] = {}
        for up in completed_uploads:
            key = up.uploaded_by_teacher_id
            if key not in latest_per_teacher:
                latest_per_teacher[key] = up

        deduped_pairs: Dict[Tuple[int, int], Dict[str, Any]] = {}

        if latest_per_teacher:
            # Process oldest-to-newest so newest teacher upload wins only if identical (student, subject) exists
            ordered_uploads = sorted(
                latest_per_teacher.values(),
                key=lambda u: (u.upload_date or datetime.min, u.id),
            )
            for up in ordered_uploads:
                batch_rows = MarksAnalyzerService.get_upload_batch_records(
                    db, up.id, semester=semester
                )
                for r in batch_rows:
                    eff_sem = r.student.semester if r.student else (semester or 5)
                    actual_max, eff_min, eval_status = MarksAnalyzerService._resolve_batch_row_metrics(
                        db, r, eff_sem
                    )
                    if eval_status != "REMEDIAL REQUIRED":
                        continue
                    pair = (r.student_id, r.subject_id)
                    deduped_pairs[pair] = {
                        "student": r.student,
                        "subject": r.subject,
                        "marks_obtained": r.marks_obtained,
                        "max_marks": actual_max,
                        "min_criteria": eff_min,
                        "deficit": round(max(0.0, eff_min - r.marks_obtained), 2),
                        "upload_teacher": up.teacher,
                    }
        else:
            q = db.query(StudentMark).join(Student).join(Subject).filter(
                StudentMark.status == "REMEDIAL REQUIRED"
            )
            if semester is not None:
                q = q.filter(Student.semester == semester)
            for m in q.all():
                eff_sem = m.student.semester if m.student else (semester or 5)
                actual_max, eff_min, eval_status = MarksAnalyzerService._resolve_batch_row_metrics(
                    db, m, eff_sem
                )
                if eval_status != "REMEDIAL REQUIRED":
                    continue
                pair = (m.student_id, m.subject_id)
                deduped_pairs[pair] = {
                    "student": m.student,
                    "subject": m.subject,
                    "marks_obtained": m.marks_obtained,
                    "max_marks": actual_max,
                    "min_criteria": eff_min,
                    "deficit": round(max(0.0, eff_min - m.marks_obtained), 2),
                    "upload_teacher": m.subject.assigned_teacher if m.subject else None,
                }

        return list(deduped_pairs.values())

    @staticmethod
    def get_consolidated_university_remedial_list(
        db: Session,
        semester: Optional[int] = 5,
        search: Optional[str] = None,
        faculty: Optional[str] = None,
        subject: Optional[str] = None,
        student: Optional[str] = None,
        date: Optional[str] = None
    ) -> ConsolidatedRemedialResponse:
        entries = MarksAnalyzerService.get_active_university_remedial_entries(db, semester=semester)

        # Preload remedial classes and student enrollments for schedule metadata
        all_classes = db.query(RemedialClass).order_by(
            RemedialClass.session_date.asc(), RemedialClass.start_time.asc(), RemedialClass.id.asc()
        ).all()
        classes_by_subject: Dict[int, List[RemedialClass]] = {}
        for rc in all_classes:
            classes_by_subject.setdefault(rc.subject_id, []).append(rc)

        enrolled_map: Dict[Tuple[int, int], RemedialClass] = {}
        for enr in db.query(RemedialEnrollment).all():
            if enr.remedial_class:
                enrolled_map[(enr.student_id, enr.remedial_class.subject_id)] = enr.remedial_class

        all_records: List[ConsolidatedRemedialRecord] = []
        faculty_opts = set()
        subject_opts: Dict[str, str] = {}
        date_opts = set()

        for item in entries:
            st = item["student"]
            sub = item["subject"]
            up_teacher = item.get("upload_teacher")

            rc = enrolled_map.get((st.id, sub.id))
            if rc is None:
                candidates = classes_by_subject.get(sub.id, [])
                published = [c for c in candidates if c.is_published]
                rc = published[0] if published else (candidates[0] if candidates else None)

            if rc is not None:
                fac_name = (rc.faculty_name or "").strip() or (
                    rc.teacher.name if rc.teacher else "Not Assigned"
                )
                t_id = rc.teacher_id
                sess_date = (rc.session_date or "").strip() or None
                sess_day = MarksAnalyzerService.get_day_of_week(sess_date)
                start_t = (rc.start_time or "").strip() or "Not Assigned"
                end_t = (rc.end_time or "").strip() or "Not Assigned"
                timing = (
                    f"{start_t} - {end_t}"
                    if (rc.start_time and rc.end_time and rc.start_time.strip() and rc.end_time.strip())
                    else "Not Assigned"
                )
                room = (rc.classroom or "").strip() or "Not Assigned"
                rc_id = rc.id
                is_pub = bool(rc.is_published)
            else:
                fac_name = "Not Assigned"
                t_id = None
                sess_date = None
                sess_day = "Not Assigned"
                start_t = "Not Assigned"
                end_t = "Not Assigned"
                timing = "Not Assigned"
                room = "Not Assigned"
                rc_id = None
                is_pub = False

            faculty_opts.add(fac_name)
            subject_opts[sub.code] = sub.name
            if sess_date:
                date_opts.add(sess_date)

            all_records.append(ConsolidatedRemedialRecord(
                student_id=st.id,
                usn=st.usn,
                student_name=st.name,
                department=st.department,
                semester=st.semester,
                subject_id=sub.id,
                subject_code=sub.code,
                subject_name=sub.name,
                marks_obtained=item["marks_obtained"],
                max_marks=item["max_marks"],
                min_criteria=item["min_criteria"],
                deficit=item["deficit"],
                teacher_id=t_id,
                faculty_name=fac_name,
                remedial_class_id=rc_id,
                session_date=sess_date,
                session_day=sess_day,
                start_time=start_t,
                end_time=end_t,
                timing=timing,
                classroom=room,
                room_number=room,
                is_published=is_pub,
            ))

        filtered = all_records
        if search:
            q = search.strip().lower()
            filtered = [
                r for r in filtered
                if q in r.student_name.lower()
                or q in r.usn.lower()
                or q in r.subject_code.lower()
                or q in r.subject_name.lower()
                or q in r.faculty_name.lower()
            ]
        if faculty:
            f_q = faculty.strip().lower()
            filtered = [r for r in filtered if f_q in r.faculty_name.lower()]
        if subject:
            s_q = subject.strip().lower()
            filtered = [
                r for r in filtered
                if s_q == r.subject_code.lower() or s_q in r.subject_name.lower() or s_q in r.subject_code.lower()
            ]
        if student:
            st_q = student.strip().lower()
            filtered = [r for r in filtered if st_q in r.student_name.lower() or st_q in r.usn.lower()]
        if date:
            d_q = date.strip()
            filtered = [r for r in filtered if r.session_date == d_q]

        filtered.sort(key=lambda r: (r.usn, r.subject_code))
        unique_students = len({r.student_id for r in filtered})

        return ConsolidatedRemedialResponse(
            unique_student_count=unique_students,
            total_remedial_assignments=len(filtered),
            records=filtered,
            filter_options={
                "faculties": sorted(faculty_opts),
                "subjects": [{"code": k, "name": v} for k, v in sorted(subject_opts.items())],
                "dates": sorted(date_opts),
            },
        )
