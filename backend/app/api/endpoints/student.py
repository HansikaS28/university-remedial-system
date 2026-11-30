from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.models import Student, Subject, StudentMark, RemedialClass, RemedialEnrollment, EligibilityCriteria
from app.schemas.schemas import StudentMarksResponse, RemedialClassResponse
from app.api.deps import get_current_student
from app.services.marks_analyzer import MarksAnalyzerService

router = APIRouter()

@router.get("/dashboard", response_model=StudentMarksResponse)
def get_student_dashboard(
    current_student: Student = Depends(get_current_student),
    db: Session = Depends(get_db)
):
    return MarksAnalyzerService.get_student_report(db, current_student.id)

@router.get("/marks")
def get_student_marks(
    current_student: Student = Depends(get_current_student),
    db: Session = Depends(get_db)
):
    report = MarksAnalyzerService.get_student_report(db, current_student.id)
    return report.marks

@router.get("/schedule")
def get_student_remedial_schedule(
    current_student: Student = Depends(get_current_student),
    db: Session = Depends(get_db)
):
    # 1. Check student's remedial status
    remedial_marks = db.query(StudentMark).filter(
        StudentMark.student_id == current_student.id,
        StudentMark.status == "REMEDIAL REQUIRED"
    ).all()

    total_marks = db.query(StudentMark).filter(
        StudentMark.student_id == current_student.id
    ).count()

    if total_marks > 0 and len(remedial_marks) == 0:
        return {
            "status": "ALL_ELIGIBLE",
            "message": "Congratulations! You are eligible in all subjects. No remedial classes are assigned.",
            "schedules": []
        }

    if not remedial_marks:
        return {
            "status": "NO_RECORDS",
            "message": "No academic marks records found. Please check back after marksheet publication.",
            "schedules": []
        }

    # Student has remedial subjects
    remedial_subject_ids = [m.subject_id for m in remedial_marks]

    # Find published remedial classes for these subjects
    published_classes = db.query(RemedialClass).filter(
        RemedialClass.subject_id.in_(remedial_subject_ids),
        RemedialClass.is_published == True
    ).order_by(RemedialClass.session_date.asc(), RemedialClass.start_time.asc()).all()

    schedule_list = []
    for c in published_classes:
        schedule_list.append({
            "id": c.id,
            "subject_code": c.subject.code,
            "subject_name": c.subject.name,
            "faculty_name": c.faculty_name,
            "session_date": c.session_date,
            "start_time": c.start_time,
            "end_time": c.end_time,
            "classroom": c.classroom,
            "additional_instructions": c.additional_instructions or "Please bring relevant course textbooks and lab manuals."
        })

    if not schedule_list:
        return {
            "status": "SCHEDULE_PENDING",
            "message": "You require remedial support in one or more subjects. Faculty schedules are currently being finalized and will be published shortly.",
            "remedial_subjects": [m.subject.name for m in remedial_marks],
            "schedules": []
        }

    return {
        "status": "SCHEDULED",
        "message": f"You have {len(schedule_list)} published remedial session(s) scheduled.",
        "schedules": schedule_list
    }
