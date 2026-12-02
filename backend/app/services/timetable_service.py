from typing import List, Optional, Tuple
from datetime import datetime, time
import re
from sqlalchemy.orm import Session
from app.models.models import RemedialClass, RemedialEnrollment, StudentMark, Student, MarksheetRecord
from app.schemas.schemas import RemedialClassCreate, RemedialClassUpdate, ConflictWarning
from app.services.marks_analyzer import MarksAnalyzerService

def parse_time_str(t_str: str) -> time:
    """Parses '10:00 AM', '10:00', '14:30', '02:30 PM' into datetime.time"""
    t_clean = t_str.strip().upper()
    for fmt in ("%I:%M %p", "%I:%M%p", "%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(t_clean, fmt).time()
        except ValueError:
            pass
    # Fallback default
    return time(10, 0)

def times_overlap(start1: time, end1: time, start2: time, end2: time) -> bool:
    return start1 < end2 and start2 < end1

class TimetableService:
    @staticmethod
    def check_conflicts(
        db: Session,
        session_date: str,
        start_time_str: str,
        end_time_str: str,
        classroom: str,
        faculty_name: str,
        exclude_id: Optional[int] = None
    ) -> ConflictWarning:
        new_start = parse_time_str(start_time_str)
        new_end = parse_time_str(end_time_str)

        existing_classes = db.query(RemedialClass).filter(
            RemedialClass.session_date == session_date.strip()
        )
        if exclude_id:
            existing_classes = existing_classes.filter(RemedialClass.id != exclude_id)

        for ec in existing_classes.all():
            ec_start = parse_time_str(ec.start_time)
            ec_end = parse_time_str(ec.end_time)

            if times_overlap(new_start, new_end, ec_start, ec_end):
                # Check classroom conflict
                if ec.classroom.strip().lower() == classroom.strip().lower():
                    return ConflictWarning(
                        has_conflict=True,
                        conflict_type="ROOM_CONFLICT",
                        message=f"Classroom conflict: '{classroom}' is already booked for '{ec.subject.name}' on {session_date} from {ec.start_time} to {ec.end_time}."
                    )
                # Check faculty conflict
                if ec.faculty_name.strip().lower() == faculty_name.strip().lower():
                    return ConflictWarning(
                        has_conflict=True,
                        conflict_type="FACULTY_CONFLICT",
                        message=f"Faculty conflict: Professor '{faculty_name}' is already assigned to '{ec.subject.name}' on {session_date} from {ec.start_time} to {ec.end_time}."
                    )

        return ConflictWarning(has_conflict=False, message="No timetable conflicts detected.")

    @staticmethod
    def sync_remedial_enrollments(
        db: Session,
        remedial_class: RemedialClass,
        upload_id: Optional[int] = None,
        auto_commit: bool = True
    ):
        """
        Enrolls students whose mark in the class's subject is 'REMEDIAL REQUIRED'
        from the latest confirmed marksheet upload (or StudentMark if no upload exists).
        Preserves existing schedules, attendance, and historical enrollments while avoiding duplicates.
        """
        active_upload = MarksAnalyzerService.get_latest_completed_upload(db, upload_id=upload_id)
        remedial_student_ids = []

        if active_upload is not None:
            batch_rows = MarksAnalyzerService.get_upload_batch_records(db, active_upload.id)
            remedial_student_ids = [
                r.student_id for r in batch_rows
                if r.subject_id == remedial_class.subject_id
                and MarksAnalyzerService._resolve_batch_row_metrics(db, r, r.student.semester)[2] == "REMEDIAL REQUIRED"
            ]
        else:
            remedial_student_ids = [
                m.student_id for m in db.query(StudentMark).filter(
                    StudentMark.subject_id == remedial_class.subject_id,
                    StudentMark.status == "REMEDIAL REQUIRED"
                ).all()
            ]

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
