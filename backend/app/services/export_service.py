import io
import pandas as pd
from typing import List, Optional
from sqlalchemy.orm import Session
from app.services.marks_analyzer import MarksAnalyzerService
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, landscape
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

class ExportService:
    @staticmethod
    def export_consolidated_excel(
        db: Session,
        semester: Optional[int] = 5,
        search: Optional[str] = None,
        faculty: Optional[str] = None,
        subject: Optional[str] = None,
        student: Optional[str] = None,
        date: Optional[str] = None,
    ) -> io.BytesIO:
        output = io.BytesIO()
        consolidated = MarksAnalyzerService.get_consolidated_university_remedial_list(
            db,
            semester=semester,
            search=search,
            faculty=faculty,
            subject=subject,
            student=student,
            date=date,
        )

        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            summary_df = pd.DataFrame([{
                "Unique Remedial Students": consolidated.unique_student_count,
                "Total Subject-Wise Assignments": consolidated.total_remedial_assignments,
                "Semester": semester if semester is not None else "All",
                "Faculty Filter": faculty or "All",
                "Subject Filter": subject or "All",
                "Student Filter": student or "All",
                "Date Filter": date or "All",
                "Search Query": search or "None",
            }])
            summary_df.to_excel(writer, sheet_name="Summary", index=False)

            if consolidated.records:
                rows = [
                    {
                        "Student Name": r.student_name,
                        "USN": r.usn,
                        "Subject": (
                            f"{r.subject_code} - {r.subject_name}"
                            if r.subject_code and r.subject_code != r.subject_name
                            else r.subject_name
                        ),
                        "Assigned Teacher / Faculty Name": r.faculty_name or "Not Assigned",
                        "Remedial Date": r.session_date or "Not Assigned",
                        "Day": r.session_day or "Not Assigned",
                        "Start Time": r.start_time or "Not Assigned",
                        "End Time": r.end_time or "Not Assigned",
                        "Room Number": r.room_number or r.classroom or "Not Assigned",
                        "Marks Obtained": r.marks_obtained,
                        "Max Marks": r.max_marks,
                        "Passing Criteria": r.min_criteria,
                        "Deficit": r.deficit,
                        "Published": "Yes" if r.is_published else "No",
                    }
                    for r in consolidated.records
                ]
                pd.DataFrame(rows).to_excel(writer, sheet_name="University Remedial List", index=False)
            else:
                pd.DataFrame([{
                    "Notice": "No remedial records match the selected filters."
                }]).to_excel(writer, sheet_name="University Remedial List", index=False)

            for ws in writer.sheets.values():
                for col_cells in ws.columns:
                    max_len = max(
                        len(str(cell.value)) if cell.value is not None else 0
                        for cell in col_cells
                    )
                    ws.column_dimensions[col_cells[0].column_letter].width = min(max(max_len + 3, 14), 42)

        output.seek(0)
        return output

    @staticmethod
    def export_excel(
        db: Session,
        semester: int = 5,
        subject_code: Optional[str] = None,
        teacher_id: Optional[int] = None,
        allow_global_fallback: bool = True,
    ) -> io.BytesIO:
        output = io.BytesIO()
        remedial_lists = MarksAnalyzerService.get_subject_remedial_lists(
            db, semester=semester, teacher_id=teacher_id, allow_global_fallback=allow_global_fallback
        )

        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            all_rows = []
            for sub_list in remedial_lists:
                if subject_code and sub_list.subject_code.upper() != subject_code.upper():
                    continue

                sub_rows = []
                for s in sub_list.students:
                    row_data = {
                        "Subject Code": sub_list.subject_code,
                        "Subject Name": sub_list.subject_name,
                        "USN": s.usn,
                        "Student Name": s.name,
                        "Department": s.department,
                        "Semester": s.semester,
                        "Marks Obtained": s.marks_obtained,
                        "Max Marks": s.max_marks,
                        "Passing Criteria": s.min_criteria,
                        "Deficit Marks": s.deficit,
                        "Status": "REMEDIAL REQUIRED"
                    }
                    sub_rows.append(row_data)
                    all_rows.append(row_data)

                if sub_rows:
                    sheet_name = sub_list.subject_code[:31] # Excel sheet title length limit
                    df_sub = pd.DataFrame(sub_rows)
                    df_sub.to_excel(writer, sheet_name=sheet_name, index=False)

            if not all_rows:
                df_empty = pd.DataFrame([{
                    "Notice": "No students currently require remedial classes for the selected criteria."
                }])
                df_empty.to_excel(writer, sheet_name="Remedial Summary", index=False)
            else:
                df_all = pd.DataFrame(all_rows)
                df_all.to_excel(writer, sheet_name="Master Remedial List", index=False)

        output.seek(0)
        return output

    @staticmethod
    def export_pdf(
        db: Session,
        semester: int = 5,
        subject_code: Optional[str] = None,
        teacher_id: Optional[int] = None,
        allow_global_fallback: bool = True,
    ) -> io.BytesIO:
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=landscape(letter),
            rightMargin=30,
            leftMargin=30,
            topMargin=30,
            bottomMargin=30
        )

        elements = []
        styles = getSampleStyleSheet()

        title_style = ParagraphStyle(
            'UniversityTitle',
            parent=styles['Heading1'],
            fontSize=16,
            leading=20,
            alignment=1, # Center
            textColor=colors.HexColor("#1e3a8a"),
            spaceAfter=6
        )

        subtitle_style = ParagraphStyle(
            'UniversitySubtitle',
            parent=styles['Normal'],
            fontSize=11,
            leading=14,
            alignment=1,
            textColor=colors.HexColor("#475569"),
            spaceAfter=15
        )

        section_style = ParagraphStyle(
            'SectionTitle',
            parent=styles['Heading2'],
            fontSize=13,
            leading=16,
            textColor=colors.HexColor("#0f172a"),
            spaceBefore=10,
            spaceAfter=6
        )

        elements.append(Paragraph("Automated Student Performance Analysis and Remedial Class Management System", title_style))
        filter_text = f"Subject: {subject_code}" if subject_code else "All Subjects"
        elements.append(Paragraph(f"Official Remedial Class Roster &bull; Semester {semester} &bull; {filter_text}", subtitle_style))
        elements.append(Spacer(1, 10))

        remedial_lists = MarksAnalyzerService.get_subject_remedial_lists(
            db, semester=semester, teacher_id=teacher_id, allow_global_fallback=allow_global_fallback
        )

        has_data = False
        for sub_list in remedial_lists:
            if subject_code and sub_list.subject_code.upper() != subject_code.upper():
                continue

            elements.append(Paragraph(
                f"Subject: <b>{sub_list.subject_code} - {sub_list.subject_name}</b> (Criteria: Min {sub_list.min_criteria} marks &bull; Total Remedial: {sub_list.total_remedial_students})",
                section_style
            ))

            if not sub_list.students:
                elements.append(Paragraph("<i>All students in this subject are ELIGIBLE. No remedial required.</i>", styles['Normal']))
                elements.append(Spacer(1, 10))
                continue

            has_data = True
            table_data = [
                ["Sl No", "USN", "Student Name", "Department", "Sem", "Marks", "Passing Req", "Deficit", "Status"]
            ]

            for idx, s in enumerate(sub_list.students, 1):
                table_data.append([
                    str(idx),
                    s.usn,
                    s.name,
                    s.department,
                    str(s.semester),
                    f"{s.marks_obtained:.1f} / {s.max_marks:.0f}",
                    f"{s.min_criteria:.1f}",
                    f"-{s.deficit:.1f}",
                    "REMEDIAL"
                ])

            t = Table(table_data, colWidths=[40, 100, 160, 120, 40, 55, 70, 55, 75])
            t.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('ALIGN', (2, 1), (2, -1), 'LEFT'), # Name left aligned
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 9),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 6),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor("#f8fafc")),
                ('TEXTCOLOR', (-1, 1), (-1, -1), colors.HexColor("#dc2626")), # Remedial red
                ('FONTNAME', (-1, 1), (-1, -1), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 1), (-1, -1), 8),
            ]))
            elements.append(t)
            elements.append(Spacer(1, 15))

        if not has_data and not any(sub.students for sub in remedial_lists):
            elements.append(Paragraph("<b>No students currently require remedial classes.</b>", styles['Normal']))

        doc.build(elements)
        buffer.seek(0)
        return buffer
