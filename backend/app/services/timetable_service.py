from typing import List, Optional, Tuple, Set
from datetime import datetime, time
from sqlalchemy.orm import Session
from app.models.models import (
    RemedialClass,
    RemedialEnrollment,
    StudentMark,
    Student,
    Subject,
    Teacher,
    MarksheetRecord,
    MarksheetUpload,
)
from app.schemas.schemas import (
    ConflictWarning,
    ConflictDetail,
    RemedialClassCreate,
    RemedialClassUpdate,
    RemedialClassResponse,
)
from app.services.marks_analyzer import MarksAnalyzerService


def try_parse_time_str(t_str: str) -> time:
    """Strictly parse time strings such as '10:00 AM', '10:00', '14:30', or '02:30 PM'."""
    t_clean = (t_str or "").strip().upper()
    for fmt in ("%I:%M %p", "%I:%M%p", "%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(t_clean, fmt).time()
        except ValueError:
            pass
    raise ValueError(f"Invalid time format '{t_str}'. Use formats like '10:00 AM' or '14:30'.")


def parse_time_str(t_str: str) -> time:
    """Parses '10:00 AM', '10:00', '14:30', '02:30 PM' into datetime.time."""
    try:
        return try_parse_time_str(t_str)
    except ValueError:
        return time(10, 0)


def validate_schedule_slot(session_date: str, start_time_str: str, end_time_str: str) -> Tuple[str, time, time]:
    """Validate YYYY-MM-DD session_date and ensure end_time is strictly after start_time."""
    clean_date = (session_date or "").strip()
    try:
        datetime.strptime(clean_date, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError(f"Invalid session date '{session_date}'. Expected YYYY-MM-DD.") from exc

    start_t = try_parse_time_str(start_time_str)
    end_t = try_parse_time_str(end_time_str)
    if end_t <= start_t:
        raise ValueError("End time must be strictly after start time.")
    return clean_date, start_t, end_t


def times_overlap(start1: time, end1: time, start2: time, end2: time) -> bool:
    return start1 < end2 and start2 < end1


def resolve_room_input(
    classroom: Optional[str] = None,
    room_number: Optional[str] = None,
    required: bool = False,
) -> str:
    """Resolve classroom/room_number aliases and reject mismatched non-empty values."""
    c_val = (classroom or "").strip() if classroom is not None else ""
    r_val = (room_number or "").strip() if room_number is not None else ""
    if c_val and r_val and c_val != r_val:
        raise ValueError(
            "Conflicting room values: 'classroom' and 'room_number' must match when both are provided."
        )
    resolved = r_val or c_val
    if required and not resolved:
        raise ValueError("Room number is required.")
    return resolved


class TimetableService:
    @staticmethod
    def get_subject_remedial_student_ids(
        db: Session,
        subject_id: int,
        upload_id: Optional[int] = None,
        class_id: Optional[int] = None,
    ) -> List[int]:
        """
        Resolve student IDs requiring remedial for a subject from the specified upload,
        or the latest completed upload containing that subject (falling back to StudentMark
        only when no completed upload has records for that subject).
        """
        student_ids: Set[int] = set()

        target_upload = MarksAnalyzerService.get_latest_completed_upload(db, upload_id=upload_id)
        if upload_id is None:
            # Prefer the newest COMPLETED upload that actually evaluated this subject
            rec_upload = (
                db.query(MarksheetUpload)
                .join(MarksheetRecord, MarksheetRecord.marksheet_id == MarksheetUpload.id)
                .filter(
                    MarksheetUpload.status == "COMPLETED",
                    MarksheetRecord.subject_id == subject_id,
                )
                .order_by(MarksheetUpload.upload_date.desc(), MarksheetUpload.id.desc())
                .first()
            )
            legacy_upload = (
                db.query(MarksheetUpload)
                .join(StudentMark, StudentMark.marksheet_id == MarksheetUpload.id)
                .filter(
                    MarksheetUpload.status == "COMPLETED",
                    StudentMark.subject_id == subject_id,
                )
                .order_by(MarksheetUpload.upload_date.desc(), MarksheetUpload.id.desc())
                .first()
            )
            candidates = [u for u in (rec_upload, legacy_upload) if u is not None]
            if candidates:
                target_upload = max(candidates, key=lambda u: (u.upload_date or datetime.min, u.id))
            else:
                target_upload = None

        if target_upload is not None:
            batch_rows = MarksAnalyzerService.get_upload_batch_records(db, target_upload.id)
            for r in batch_rows:
                if r.subject_id != subject_id:
                    continue
                eff_sem = r.student.semester if r.student else 5
                if MarksAnalyzerService._resolve_batch_row_metrics(db, r, eff_sem)[2] == "REMEDIAL REQUIRED":
                    student_ids.add(r.student_id)
        else:
            has_any_completed = db.query(MarksheetUpload.id).filter(
                MarksheetUpload.status == "COMPLETED"
            ).first() is not None
            if not has_any_completed or upload_id is None:
                for m in db.query(StudentMark).filter(
                    StudentMark.subject_id == subject_id,
                    StudentMark.status == "REMEDIAL REQUIRED",
                ).all():
                    student_ids.add(m.student_id)

        if class_id is not None:
            for e in db.query(RemedialEnrollment).filter(
                RemedialEnrollment.remedial_class_id == class_id
            ).all():
                student_ids.add(e.student_id)

        return sorted(student_ids)

    @staticmethod
    def check_conflicts(
        db: Session,
        session_date: str,
        start_time_str: str,
        end_time_str: str,
        classroom: str,
        faculty_name: str,
        subject_id: Optional[int] = None,
        teacher_id: Optional[int] = None,
        exclude_id: Optional[int] = None,
        strict_validate: bool = False,
    ) -> ConflictWarning:
        if strict_validate:
            clean_date, new_start, new_end = validate_schedule_slot(
                session_date, start_time_str, end_time_str
            )
        else:
            clean_date = (session_date or "").strip()
            new_start = parse_time_str(start_time_str)
            new_end = parse_time_str(end_time_str)

        existing_classes = db.query(RemedialClass).filter(
            RemedialClass.session_date == clean_date
        )
        if exclude_id:
            existing_classes = existing_classes.filter(RemedialClass.id != exclude_id)

        candidate_student_ids: Set[int] = set()
        if subject_id is not None:
            candidate_student_ids = set(
                TimetableService.get_subject_remedial_student_ids(
                    db, subject_id=subject_id, class_id=exclude_id
                )
            )

        conflicts: List[ConflictDetail] = []

        for ec in existing_classes.all():
            ec_start = parse_time_str(ec.start_time)
            ec_end = parse_time_str(ec.end_time)

            if not times_overlap(new_start, new_end, ec_start, ec_end):
                continue

            sub_label = f"{ec.subject.code} - {ec.subject.name}" if ec.subject else f"Subject #{ec.subject_id}"

            # 1. Classroom conflict
            if classroom and ec.classroom.strip().lower() == classroom.strip().lower():
                conflicts.append(ConflictDetail(
                    conflict_type="ROOM_CONFLICT",
                    message=(
                        f"Classroom conflict: '{classroom}' is already booked for '{ec.subject.name}' "
                        f"on {clean_date} from {ec.start_time} to {ec.end_time}."
                    ),
                    conflicting_class_id=ec.id,
                ))

            # 2. Faculty conflict (match by teacher_id or normalized faculty name)
            same_teacher_id = (
                teacher_id is not None and ec.teacher_id is not None and ec.teacher_id == teacher_id
            )
            same_faculty_name = (
                bool(faculty_name)
                and bool(ec.faculty_name)
                and ec.faculty_name.strip().lower() == faculty_name.strip().lower()
            )
            if same_teacher_id or same_faculty_name:
                fac_label = faculty_name or ec.faculty_name
                conflicts.append(ConflictDetail(
                    conflict_type="FACULTY_CONFLICT",
                    message=(
                        f"Faculty conflict: Professor '{fac_label}' is already assigned to '{ec.subject.name}' "
                        f"on {clean_date} from {ec.start_time} to {ec.end_time}."
                    ),
                    conflicting_class_id=ec.id,
                ))

            # 3. Student schedule overlap conflict
            if candidate_student_ids:
                ec_student_ids = set(
                    TimetableService.get_subject_remedial_student_ids(
                        db, subject_id=ec.subject_id, class_id=ec.id
                    )
                )
                overlap_ids = sorted(candidate_student_ids & ec_student_ids)
                if overlap_ids:
                    overlapping_students = db.query(Student).filter(Student.id.in_(overlap_ids)).all()
                    affected_labels = [f"{s.name} ({s.usn})" for s in overlapping_students]
                    preview_names = ", ".join(affected_labels[:3])
                    extra = f" (+{len(affected_labels) - 3} more)" if len(affected_labels) > 3 else ""
                    conflicts.append(ConflictDetail(
                        conflict_type="STUDENT_CONFLICT",
                        message=(
                            f"Student conflict: {len(affected_labels)} student(s) ({preview_names}{extra}) "
                            f"also have {sub_label} on {clean_date} from {ec.start_time} to {ec.end_time}."
                        ),
                        conflicting_class_id=ec.id,
                        affected_students=affected_labels,
                    ))

        if conflicts:
            primary = conflicts[0]
            combined_msg = primary.message if len(conflicts) == 1 else " | ".join(c.message for c in conflicts)
            return ConflictWarning(
                has_conflict=True,
                conflict_type=primary.conflict_type,
                message=combined_msg,
                conflicts=conflicts,
            )

        return ConflictWarning(has_conflict=False, message="No timetable conflicts detected.", conflicts=[])

    @staticmethod
    def sync_remedial_enrollments(
        db: Session,
        remedial_class: RemedialClass,
        upload_id: Optional[int] = None,
        auto_commit: bool = True
    ):
        """
        Enrolls students whose mark in the class's subject is 'REMEDIAL REQUIRED'
        from the specified upload or active subject batch.
        Preserves existing schedules, attendance, and historical enrollments while avoiding duplicates.
        """
        remedial_student_ids = TimetableService.get_subject_remedial_student_ids(
            db,
            subject_id=remedial_class.subject_id,
            upload_id=upload_id,
        )

        existing_enrollment_ids = {
            e.student_id for e in db.query(RemedialEnrollment).filter(
                RemedialEnrollment.remedial_class_id == remedial_class.id
            ).all()
        }

        for sid in remedial_student_ids:
            if sid not in existing_enrollment_ids:
                enrollment = RemedialEnrollment(
                    remedial_class_id=remedial_class.id,
                    student_id=sid,
                    attendance_status="ENROLLED"
                )
                db.add(enrollment)
                existing_enrollment_ids.add(sid)

        if auto_commit:
            db.commit()
        else:
            db.flush()

    @staticmethod
    def sync_enrollments_for_upload(
        db: Session,
        upload_id: int,
        auto_commit: bool = True
    ) -> int:
        """
        After a new marksheet upload is confirmed, enroll newly identified remedial
        students from that upload into any existing remedial classes for matching subjects,
        without deleting schedules, attendance, or historical enrollment records.
        """
        batch_rows = MarksAnalyzerService.get_upload_batch_records(db, upload_id)
        if not batch_rows:
            return 0

        subject_ids = {r.subject_id for r in batch_rows}
        matching_classes = db.query(RemedialClass).filter(
            RemedialClass.subject_id.in_(subject_ids)
        ).all()

        for rem_class in matching_classes:
            TimetableService.sync_remedial_enrollments(
                db, rem_class, upload_id=upload_id, auto_commit=False
            )

        if auto_commit:
            db.commit()
        else:
            db.flush()

        return len(matching_classes)

    @staticmethod
    def serialize_class(db: Session, rem_class: RemedialClass) -> RemedialClassResponse:
        enrolled_count = db.query(RemedialEnrollment).filter(
            RemedialEnrollment.remedial_class_id == rem_class.id
        ).count()
        room_val = (rem_class.classroom or "").strip() or "Not Assigned"
        return RemedialClassResponse(
            id=rem_class.id,
            subject_id=rem_class.subject_id,
            subject_code=rem_class.subject.code,
            subject_name=rem_class.subject.name,
            teacher_id=rem_class.teacher_id,
            faculty_name=rem_class.faculty_name,
            session_date=rem_class.session_date,
            session_day=MarksAnalyzerService.get_day_of_week(rem_class.session_date),
            start_time=rem_class.start_time,
            end_time=rem_class.end_time,
            classroom=room_val,
            room_number=room_val,
            additional_instructions=rem_class.additional_instructions,
            is_published=rem_class.is_published,
            enrolled_student_count=enrolled_count,
            created_at=rem_class.created_at,
        )

    @staticmethod
    def create_class_schedule(
        db: Session,
        data: RemedialClassCreate,
        assigned_teacher: Optional[Teacher] = None,
        allow_conflict_override: bool = False,
    ) -> RemedialClassResponse:
        subject = db.query(Subject).filter(Subject.id == data.subject_id).first()
        if not subject:
            raise LookupError("Subject not found")

        resolved_teacher_id = assigned_teacher.id if assigned_teacher else None
        resolved_faculty_name = (
            (data.faculty_name or "").strip()
            or (assigned_teacher.name if assigned_teacher else "")
        )
        if not resolved_faculty_name:
            raise ValueError("Faculty name is required.")

        resolved_room = resolve_room_input(
            classroom=data.classroom,
            room_number=data.room_number,
            required=True,
        )

        clean_date, _, _ = validate_schedule_slot(
            data.session_date, data.start_time, data.end_time
        )

        conflict = TimetableService.check_conflicts(
            db=db,
            session_date=clean_date,
            start_time_str=data.start_time,
            end_time_str=data.end_time,
            classroom=resolved_room,
            faculty_name=resolved_faculty_name,
            subject_id=subject.id,
            teacher_id=resolved_teacher_id,
            strict_validate=True,
        )

        if conflict.has_conflict and not allow_conflict_override:
            raise PermissionError(f"{conflict.conflict_type}: {conflict.message}")

        rem_class = RemedialClass(
            subject_id=subject.id,
            teacher_id=resolved_teacher_id,
            faculty_name=resolved_faculty_name,
            session_date=clean_date,
            start_time=data.start_time.strip(),
            end_time=data.end_time.strip(),
            classroom=resolved_room,
            additional_instructions=data.additional_instructions,
            is_published=data.is_published,
        )
        db.add(rem_class)
        db.flush()

        TimetableService.sync_remedial_enrollments(db, rem_class, auto_commit=False)
        db.commit()
        db.refresh(rem_class)
        return TimetableService.serialize_class(db, rem_class)

    @staticmethod
    def update_class_schedule(
        db: Session,
        rem_class: RemedialClass,
        data: RemedialClassUpdate,
        reassigned_teacher: Optional[Teacher] = None,
        allow_conflict_override: bool = False,
    ) -> RemedialClassResponse:
        updates = data.model_dump(exclude_unset=True)
        if "classroom" in updates or "room_number" in updates:
            has_c = "classroom" in updates
            has_r = "room_number" in updates
            resolved_room = resolve_room_input(
                classroom=updates.get("classroom") if has_c else None,
                room_number=updates.pop("room_number") if has_r else None,
                required=True,
            )
            updates["classroom"] = resolved_room

        target_subject_id = updates.get("subject_id", rem_class.subject_id)
        subject = db.query(Subject).filter(Subject.id == target_subject_id).first()
        if not subject:
            raise LookupError("Subject not found")

        target_teacher_id = (
            reassigned_teacher.id if reassigned_teacher is not None
            else updates.get("teacher_id", rem_class.teacher_id)
        )
        if reassigned_teacher is not None:
            target_faculty = updates.get("faculty_name") or reassigned_teacher.name
        else:
            target_faculty = updates.get("faculty_name", rem_class.faculty_name)

        target_date = updates.get("session_date", rem_class.session_date)
        target_start = updates.get("start_time", rem_class.start_time)
        target_end = updates.get("end_time", rem_class.end_time)
        target_room = (updates.get("classroom", rem_class.classroom) or "").strip()
        if not target_room:
            raise ValueError("Room number is required.")

        clean_date, _, _ = validate_schedule_slot(target_date, target_start, target_end)

        conflict = TimetableService.check_conflicts(
            db=db,
            session_date=clean_date,
            start_time_str=target_start,
            end_time_str=target_end,
            classroom=target_room,
            faculty_name=target_faculty,
            subject_id=target_subject_id,
            teacher_id=target_teacher_id,
            exclude_id=rem_class.id,
            strict_validate=True,
        )

        if conflict.has_conflict and not allow_conflict_override:
            raise PermissionError(f"{conflict.conflict_type}: {conflict.message}")

        for field, val in updates.items():
            if field in ("session_date", "start_time", "end_time", "classroom", "faculty_name") and isinstance(val, str):
                setattr(rem_class, field, val.strip())
            else:
                setattr(rem_class, field, val)

        if reassigned_teacher is not None:
            rem_class.teacher_id = reassigned_teacher.id
            if "faculty_name" not in updates or not updates.get("faculty_name"):
                rem_class.faculty_name = reassigned_teacher.name

        rem_class.session_date = clean_date
        db.flush()

        TimetableService.sync_remedial_enrollments(db, rem_class, auto_commit=False)
        db.commit()
        db.refresh(rem_class)
        return TimetableService.serialize_class(db, rem_class)
