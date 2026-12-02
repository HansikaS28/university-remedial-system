import os
import pandas as pd
from datetime import datetime
from app.core.database import engine, Base, SessionLocal
from app.core.security import get_password_hash
from app.core.config import settings
from app.models.models import (
    User, Teacher, Student, Subject, EligibilityCriteria,
    StudentMark, RemedialClass, RemedialEnrollment, MarksheetUpload
)
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
import docx

def init_db():
    Base.metadata.create_all(bind=engine)

def seed_data():
    init_db()
    db = SessionLocal()

    try:
        # 1. Create Teacher
        is_production = settings.ENVIRONMENT.lower() == "production"

        if is_production:
            teacher_username = settings.INITIAL_TEACHER_USERNAME
            teacher_password = settings.INITIAL_TEACHER_PASSWORD
            teacher_email = settings.INITIAL_TEACHER_EMAIL or "teacher@university.edu"

            if not teacher_username or not teacher_password:
                raise RuntimeError(
                    "Production startup check failed: INITIAL_TEACHER_USERNAME and INITIAL_TEACHER_PASSWORD "
                    "environment variables must be set for initial production deployment. "
                    "Refusing to create default demo credentials in production."
                )
        else:
            teacher_username = settings.INITIAL_TEACHER_USERNAME or "teacher"
            teacher_password = settings.INITIAL_TEACHER_PASSWORD or "teacher@123"
            teacher_email = settings.INITIAL_TEACHER_EMAIL or "teacher@university.edu"

        teacher_user = db.query(User).filter(User.username == teacher_username).first()
        if not teacher_user:
            teacher_user = User(
                username=teacher_username,
                email=teacher_email,
                hashed_password=get_password_hash(teacher_password),
                role="TEACHER",
                is_active=True,
                is_admin=True
            )
            db.add(teacher_user)
            db.flush()

            teacher_profile = Teacher(
                user_id=teacher_user.id,
                name="Prof. Rajesh Sharma",
                department="Computer Science & Engineering",
                employee_id="EMP2024CS01",
                approval_status="APPROVED"
            )
            db.add(teacher_profile)
            db.flush()
        else:
            if not teacher_user.is_admin:
                teacher_user.is_admin = True
            teacher_profile = teacher_user.teacher_profile

        # 2. Create Subjects
        subjects_data = [
            ("DBMS", "Database Management Systems", "Computer Science", 5, 20.0),
            ("CN", "Computer Networks", "Computer Science", 5, 20.0),
            ("ADA", "Analysis and Design of Algorithms", "Computer Science", 5, 20.0),
            ("AI", "Artificial Intelligence", "Computer Science", 5, 25.0),
        ]

        subject_objs = {}
        for code, name, dept, sem, min_req in subjects_data:
            sub = db.query(Subject).filter(Subject.code == code).first()
            if not sub:
                sub = Subject(code=code, name=name, department=dept, semester=sem)
                db.add(sub)
                db.flush()

                crit = EligibilityCriteria(
                    subject_id=sub.id,
                    semester=sem,
                    min_marks=min_req,
                    max_marks=50.0
                )
                db.add(crit)
                db.flush()
            subject_objs[code] = sub

        # In production, do not create demo students, demo marks, or demo remedial classes.
        # Production starts with an empty student roster for real teacher marksheet uploads.
        if is_production:
            db.commit()
            print("Production initial database setup completed (Teacher and core subjects initialized).")
            return

        # 3. Create Students and Marks (Local Development / Demo Only)
        demo_students = [
            {
                "usn": "1AB23CS001",
                "name": "Rahul",
                "email": "1ab23cs001@university.edu",
                "marks": {"DBMS": 18.0, "CN": 25.0, "ADA": 16.0, "AI": 28.0}
            },
            {
                "usn": "1AB23CS002",
                "name": "Priya Patel",
                "email": "1ab23cs002@university.edu",
                "marks": {"DBMS": 35.0, "CN": 38.0, "ADA": 42.0, "AI": 40.0}
            },
            {
                "usn": "1AB23CS003",
                "name": "Amit Kumar",
                "email": "1ab23cs003@university.edu",
                "marks": {"DBMS": 15.0, "CN": 14.0, "ADA": 19.0, "AI": 22.0}
            },
            {
                "usn": "1AB23CS004",
                "name": "Sneha Roy",
                "email": "1ab23cs004@university.edu",
                "marks": {"DBMS": 24.0, "CN": 17.0, "ADA": 29.0, "AI": 31.0}
            },
            {
                "usn": "1AB23CS005",
                "name": "Vikram Singh",
                "email": "1ab23cs005@university.edu",
                "marks": {"DBMS": 12.0, "CN": 22.0, "ADA": 11.0, "AI": 18.0}
            }
        ]

        student_objs = {}
        for s_data in demo_students:
            usn = s_data["usn"]
            s_user = db.query(User).filter(User.username == usn).first()
            if not s_user:
                s_user = User(
                    username=usn,
                    email=s_data["email"],
                    hashed_password=get_password_hash(f"{usn.lower()}@123"),
                    role="STUDENT",
                    is_active=True
                )
                db.add(s_user)
                db.flush()

                student = Student(
                    user_id=s_user.id,
                    usn=usn,
                    name=s_data["name"],
                    department="Computer Science & Engineering",
                    semester=5,
                    email=s_data["email"]
                )
                db.add(student)
                db.flush()
            else:
                student = s_user.student_profile
            student_objs[usn] = student

            # Marks
            for sub_code, mark_val in s_data["marks"].items():
                sub = subject_objs[sub_code]
                status = "ELIGIBLE" if mark_val >= 20.0 else "REMEDIAL REQUIRED"
                mark_rec = db.query(StudentMark).filter(
                    StudentMark.student_id == student.id,
                    StudentMark.subject_id == sub.id
                ).first()
                if not mark_rec:
                    mark_rec = StudentMark(
                        student_id=student.id,
                        subject_id=sub.id,
                        marks_obtained=mark_val,
                        max_marks=50.0,
                        status=status
                    )
                    db.add(mark_rec)
                else:
                    mark_rec.marks_obtained = mark_val
                    mark_rec.status = status

        # 4. Remedial Classes
        classes_data = [
            {
                "sub_code": "DBMS",
                "faculty": "Prof. Rajesh Sharma",
                "date": "2026-12-05",
                "start": "10:00 AM",
                "end": "11:00 AM",
                "room": "Room 204",
                "notes": "Bring relational algebra notes and SQL workbench setup.",
                "is_published": True
            },
            {
                "sub_code": "ADA",
                "faculty": "Prof. Rajesh Sharma",
                "date": "2026-12-06",
                "start": "11:30 AM",
                "end": "12:30 PM",
                "room": "Room 302",
                "notes": "Detailed review of dynamic programming and greedy strategies.",
                "is_published": True
            },
            {
                "sub_code": "CN",
                "faculty": "Dr. Ananya Iyer",
                "date": "2026-12-07",
                "start": "02:00 PM",
                "end": "03:00 PM",
                "room": "Room 204",
                "notes": "Packet tracing and TCP sliding window review.",
                "is_published": False # Draft schedule
            }
        ]

        for c_data in classes_data:
            sub = subject_objs[c_data["sub_code"]]
            rem_class = db.query(RemedialClass).filter(
                RemedialClass.subject_id == sub.id,
                RemedialClass.session_date == c_data["date"]
            ).first()

            if not rem_class:
                rem_class = RemedialClass(
                    subject_id=sub.id,
                    teacher_id=teacher_profile.id,
                    faculty_name=c_data["faculty"],
                    session_date=c_data["date"],
                    start_time=c_data["start"],
                    end_time=c_data["end"],
                    classroom=c_data["room"],
                    additional_instructions=c_data["notes"],
                    is_published=c_data["is_published"]
                )
                db.add(rem_class)
                db.flush()

            # Enroll remedial students for this subject
            remedial_students = db.query(StudentMark).filter(
                StudentMark.subject_id == sub.id,
                StudentMark.status == "REMEDIAL REQUIRED"
            ).all()

            for m in remedial_students:
                enroll = db.query(RemedialEnrollment).filter(
                    RemedialEnrollment.remedial_class_id == rem_class.id,
                    RemedialEnrollment.student_id == m.student_id
                ).first()
                if not enroll:
                    enroll = RemedialEnrollment(
                        remedial_class_id=rem_class.id,
                        student_id=m.student_id,
                        attendance_status="ENROLLED"
                    )
                    db.add(enroll)

        db.commit()
        print("Database seeded successfully!")
    finally:
        db.close()

def generate_sample_files():
    sample_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "sample_files")
    os.makedirs(sample_dir, exist_ok=True)

    data = [
        {"USN": "1AB23CS001", "Student Name": "Rahul", "Department": "Computer Science", "Semester": 5, "DBMS": 18, "CN": 25, "ADA": 16, "AI": 28},
        {"USN": "1AB23CS002", "Student Name": "Priya Patel", "Department": "Computer Science", "Semester": 5, "DBMS": 35, "CN": 38, "ADA": 42, "AI": 40},
        {"USN": "1AB23CS003", "Student Name": "Amit Kumar", "Department": "Computer Science", "Semester": 5, "DBMS": 15, "CN": 14, "ADA": 19, "AI": 22},
        {"USN": "1AB23CS004", "Student Name": "Sneha Roy", "Department": "Computer Science", "Semester": 5, "DBMS": 24, "CN": 17, "ADA": 29, "AI": 31},
        {"USN": "1AB23CS005", "Student Name": "Vikram Singh", "Department": "Computer Science", "Semester": 5, "DBMS": 12, "CN": 22, "ADA": 11, "AI": 18},
        {"USN": "1AB23CS006", "Student Name": "Ananya Sen", "Department": "Computer Science", "Semester": 5, "DBMS": 28, "CN": 30, "ADA": 25, "AI": 26},
        {"USN": "1AB23CS007", "Student Name": "Rohan Gupta", "Department": "Computer Science", "Semester": 5, "DBMS": 19, "CN": 21, "ADA": 14, "AI": 29},
        {"USN": "1AB23CS008", "Student Name": "Kavya Murthy", "Department": "Computer Science", "Semester": 5, "DBMS": 31, "CN": 19, "ADA": 33, "AI": 35},
    ]

    df = pd.DataFrame(data)

    # 1. Excel (.xlsx)
    xlsx_path = os.path.join(sample_dir, "sample_marksheet.xlsx")
    df.to_excel(xlsx_path, index=False)

    # 2. CSV (.csv)
    csv_path = os.path.join(sample_dir, "sample_marksheet.csv")
    df.to_csv(csv_path, index=False)

    # 3. Word (.docx)
    docx_path = os.path.join(sample_dir, "sample_marksheet.docx")
    doc = docx.Document()
    doc.add_heading("University Examination - Marks Report", 0)
    table = doc.add_table(rows=1, cols=len(df.columns))
    hdr_cells = table.rows[0].cells
    for i, col in enumerate(df.columns):
        hdr_cells[i].text = str(col)
    for _, row in df.iterrows():
        row_cells = table.add_row().cells
        for i, col in enumerate(df.columns):
            row_cells[i].text = str(row[col])
    doc.save(docx_path)

    # 4. PDF (.pdf)
    pdf_path = os.path.join(sample_dir, "sample_marksheet.pdf")
    pdf_doc = SimpleDocTemplate(pdf_path, pagesize=letter, rightMargin=20, leftMargin=20, topMargin=20, bottomMargin=20)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph("Department of Computer Science & Engineering", styles['Heading1']),
        Paragraph("Semester 5 - Midterm Examination Marksheet", styles['Heading2']),
        Spacer(1, 10)
    ]
    pdf_table_data = [list(df.columns)]
    for _, row in df.iterrows():
        pdf_table_data.append([str(val) for val in row])
    t = Table(pdf_table_data)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
    ]))
    elements.append(t)
    pdf_doc.build(elements)

    print("Sample test files generated:", [xlsx_path, csv_path, docx_path, pdf_path])

if __name__ == "__main__":
    seed_data()
    generate_sample_files()
