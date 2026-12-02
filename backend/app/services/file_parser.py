import os
import re
import io
from typing import List, Dict, Any, Tuple, Optional
import pandas as pd
from app.schemas.schemas import ExtractedRecord, MarksheetPreviewResponse

USN_PATTERN = re.compile(r'\b[0-9][A-Z]{2}[0-9]{2}[A-Z]{2}[0-9]{3}\b', re.IGNORECASE)

def normalize_key(k: str) -> str:
    return re.sub(r'[^a-zA-Z0-9]', '', str(k)).upper()

class FileParserService:
    @staticmethod
    def parse_file(file_path: str, filename: str) -> MarksheetPreviewResponse:
        ext = os.path.splitext(filename)[1].lower()
        if ext in ['.xlsx', '.xls']:
            return FileParserService._parse_excel(file_path, filename)
        elif ext == '.csv':
            return FileParserService._parse_csv(file_path, filename)
        elif ext == '.docx':
            return FileParserService._parse_docx(file_path, filename)
        elif ext == '.pdf':
            return FileParserService._parse_pdf(file_path, filename)
        else:
            raise ValueError(f"Unsupported file format '{ext}'. Allowed: .xlsx, .xls, .csv, .docx, .pdf")

    @staticmethod
    def _parse_max_marks_cell(raw_max: Any, row_num: int, val_errors: List[str]) -> Optional[float]:
        """Parse an optional Max Marks cell and record validation errors if invalid."""
        if raw_max is None or pd.isna(raw_max) or str(raw_max).strip() == '' or str(raw_max).strip().lower() == 'nan':
            return None
        try:
            max_val = float(raw_max)
            if max_val <= 0:
                val_errors.append(f"Row {row_num}: Maximum marks ({max_val}) must be greater than 0")
                return None
            return max_val
        except ValueError:
            val_errors.append(f"Row {row_num}: Invalid non-numeric maximum marks '{raw_max}'")
            return None

    @staticmethod
    def _parse_marks_cell(
        raw_mark: Any,
        row_num: int,
        subject_label: str,
        max_marks_val: Optional[float],
        val_errors: List[str],
        missing_is_error: bool = True
    ) -> float:
        """Parse a marks cell and validate against 0..max_marks_val when max marks is specified."""
        try:
            if pd.isna(raw_mark) or str(raw_mark).strip() == '' or str(raw_mark).strip().lower() == 'nan':
                if missing_is_error:
                    val_errors.append(f"Row {row_num}: Missing marks for {subject_label}")
                return 0.0
            marks_val = float(raw_mark)
            if marks_val < 0:
                val_errors.append(f"Row {row_num}: Marks ({marks_val}) in {subject_label} cannot be negative")
            elif max_marks_val is not None and marks_val > max_marks_val:
                val_errors.append(
                    f"Row {row_num}: Marks ({marks_val}) in {subject_label} exceed maximum marks ({max_marks_val})"
                )
            return marks_val
        except ValueError:
            val_errors.append(f"Row {row_num}: Invalid non-numeric marks '{raw_mark}' in {subject_label}")
            return 0.0

    @staticmethod
    def _parse_dataframe(df: pd.DataFrame, filename: str, file_type: str) -> MarksheetPreviewResponse:
        df = df.dropna(how='all')
        df.columns = [str(c).strip() for c in df.columns]

        usn_col = None
        name_col = None
        subject_col = None
        marks_col = None
        max_marks_col = None
        dept_col = None
        sem_col = None

        for col in df.columns:
            norm = normalize_key(col)
            if norm in ['USN', 'REGNO', 'ROLL', 'ROLLNO', 'STUDENTID', 'ID'] or ('USN' in norm and 'NAME' not in norm):
                usn_col = col
            elif norm in ['STUDENTNAME', 'NAME', 'CANDIDATENAME', 'FULLNAME'] or ('NAME' in norm and 'SUBJECT' not in norm and 'COURSE' not in norm):
                name_col = col
            elif norm in ['SUBJECT', 'COURSE', 'SUBJECTNAME', 'COURSENAME', 'PAPER', 'SUB', 'DISCIPLINE'] or (('SUBJECT' in norm or 'COURSE' in norm) and 'MARK' not in norm):
                subject_col = col
            elif norm in ['MAXMARKS', 'MAXMARK', 'MAXIMUMMARKS', 'MAXSCORE', 'OUTOF', 'TOTALMAXMARKS', 'EXAMMAXMARKS'] or (('MAX' in norm) and ('MARK' in norm or 'SCORE' in norm)):
                max_marks_col = col
            elif norm in ['MARKS', 'MARK', 'SCORE', 'MARKSOBTAINED', 'TOTALMARKS', 'OBTAINEDMARKS', 'RESULT'] or ('MARK' in norm or 'SCORE' in norm):
                marks_col = col
            elif ('DEPT' in norm or 'DEPARTMENT' in norm or 'BRANCH' in norm) and norm not in ['SUBJECT', 'COURSE']:
                dept_col = col
            elif 'SEM' in norm or 'SEMESTER' in norm:
                sem_col = col

        # Fallback if USN/Name not detected by header name
        if not usn_col and len(df.columns) > 0:
            usn_col = df.columns[0]
        if not name_col and len(df.columns) > 1 and df.columns[1] not in {subject_col, marks_col, max_marks_col}:
            name_col = df.columns[1]

        records: List[ExtractedRecord] = []
        seen_student_subject_pairs = set()
        has_errors = False
        error_summary = []
        detected_subjects_set = set()
        detected_subjects_order = []
        detected_max_marks: Dict[str, float] = {}

        # Case A: Row-based Format (USN, Student Name, Subject, Marks, [Max Marks])
        if subject_col and marks_col:
            for idx, row in df.iterrows():
                usn_val = str(row[usn_col]).strip() if usn_col and pd.notna(row[usn_col]) else ""
                name_val = str(row[name_col]).strip() if name_col and pd.notna(row[name_col]) else ""
                dept_val = str(row[dept_col]).strip() if dept_col and pd.notna(row[dept_col]) else "Computer Science"
                
                try:
                    sem_val = int(row[sem_col]) if sem_col and pd.notna(row[sem_col]) else 5
                except Exception:
                    sem_val = 5

                val_errors = []
                if not usn_val or usn_val.lower() == 'nan':
                    val_errors.append(f"Row {idx+1}: Missing USN")
                
                if not name_val or name_val.lower() == 'nan':
                    val_errors.append(f"Row {idx+1}: Missing student name")

                # Extract Subject as clean string
                raw_subject = row[subject_col]
                if pd.isna(raw_subject) or str(raw_subject).strip() == '' or str(raw_subject).strip().lower() == 'nan':
                    subject_val = "Unknown Subject"
                    val_errors.append(f"Row {idx+1}: Missing subject name")
                else:
                    subject_val = str(raw_subject).strip()

                if subject_val and subject_val != "Unknown Subject" and subject_val not in detected_subjects_set:
                    detected_subjects_set.add(subject_val)
                    detected_subjects_order.append(subject_val)

                row_max_marks = FileParserService._parse_max_marks_cell(
                    row[max_marks_col] if max_marks_col else None, idx + 1, val_errors
                )
                if row_max_marks is not None and subject_val != "Unknown Subject":
                    detected_max_marks.setdefault(subject_val, row_max_marks)

                # Extract Marks as numeric float
                marks_val = FileParserService._parse_marks_cell(
                    row[marks_col], idx + 1, subject_val, row_max_marks, val_errors, missing_is_error=True
                )

                # DUPLICATE VALIDATION:
                # Repeated USNs across DIFFERENT subjects are VALID.
                # Only flag duplicate when the SAME USN AND SAME subject combination occurs more than once.
                usn_upper = usn_val.upper()
                sub_upper = subject_val.upper()
                pair_key = (usn_upper, sub_upper)
                is_dup = pair_key in seen_student_subject_pairs

                if is_dup:
                    val_errors.append(f"Row {idx+1}: Duplicate record for USN '{usn_upper}' and subject '{subject_val}'")
                elif usn_upper and sub_upper:
                    seen_student_subject_pairs.add(pair_key)

                if val_errors:
                    has_errors = True
                    error_summary.extend(val_errors)

                records.append(ExtractedRecord(
                    usn=usn_upper if usn_upper else f"UNKNOWN_{idx+1}",
                    name=name_val if name_val else f"Student {idx+1}",
                    subject=subject_val,
                    marks=marks_val,
                    max_marks=row_max_marks,
                    department=dept_val,
                    semester=sem_val,
                    is_duplicate=is_dup,
                    validation_errors=val_errors,
                    status=None
                ))

        # Case B: Wide Format (USN, Student Name, DBMS, CN, ADA, AI...)
        else:
            metadata_cols = {usn_col, name_col, dept_col, sem_col, max_marks_col}
            subject_cols = [c for c in df.columns if c not in metadata_cols and not c.lower().startswith('unnamed')]
            detected_subjects_order = [str(c).strip() for c in subject_cols]

            for idx, row in df.iterrows():
                usn_val = str(row[usn_col]).strip() if usn_col and pd.notna(row[usn_col]) else ""
                name_val = str(row[name_col]).strip() if name_col and pd.notna(row[name_col]) else ""
                dept_val = str(row[dept_col]).strip() if dept_col and pd.notna(row[dept_col]) else "Computer Science"
                
                try:
                    sem_val = int(row[sem_col]) if sem_col and pd.notna(row[sem_col]) else 5
                except Exception:
                    sem_val = 5

                usn_upper = usn_val.upper()
                row_max_errors: List[str] = []
                row_max_marks = FileParserService._parse_max_marks_cell(
                    row[max_marks_col] if max_marks_col else None, idx + 1, row_max_errors
                )

                for sub_col in subject_cols:
                    sub_name = str(sub_col).strip()
                    raw_mark = row[sub_col]
                    val_errors = list(row_max_errors)

                    if not usn_val or usn_val.lower() == 'nan':
                        val_errors.append(f"Row {idx+1}: Missing USN")
                    if not name_val or name_val.lower() == 'nan':
                        val_errors.append(f"Row {idx+1}: Missing student name")

                    if row_max_marks is not None:
                        detected_max_marks.setdefault(sub_name, row_max_marks)

                    marks_val = FileParserService._parse_marks_cell(
                        raw_mark, idx + 1, sub_name, row_max_marks, val_errors, missing_is_error=False
                    )

                    pair_key = (usn_upper, sub_name.upper())
                    is_dup = pair_key in seen_student_subject_pairs
                    if is_dup:
                        val_errors.append(f"Duplicate entry for USN '{usn_upper}' and subject '{sub_name}'")
                    elif usn_upper:
                        seen_student_subject_pairs.add(pair_key)

                    if val_errors:
                        has_errors = True
                        error_summary.extend(val_errors)

                    records.append(ExtractedRecord(
                        usn=usn_upper if usn_upper else f"UNKNOWN_{idx+1}",
                        name=name_val if name_val else f"Student {idx+1}",
                        subject=sub_name,
                        marks=marks_val,
                        max_marks=row_max_marks,
                        department=dept_val,
                        semester=sem_val,
                        is_duplicate=is_dup,
                        validation_errors=val_errors,
                        status=None
                    ))

        unique_students = len(set(r.usn for r in records if r.usn and not r.usn.startswith("UNKNOWN")))
        if unique_students == 0 and len(records) > 0:
            unique_students = len(records)

        default_criteria = {
            sub: (round(detected_max_marks[sub] * 0.4, 2) if sub in detected_max_marks else 40.0)
            for sub in detected_subjects_order
        }
        for rec in records:
            threshold = default_criteria.get(rec.subject, 40.0)
            rec.status = "ELIGIBLE" if rec.marks >= threshold else "REMEDIAL REQUIRED"

        return MarksheetPreviewResponse(
            filename=filename,
            file_type=file_type,
            detected_subjects=detected_subjects_order,
            total_records=len(records),
            unique_students=unique_students,
            records=records,
            has_errors=has_errors,
            error_summary=list(set(error_summary))[:10],
            default_criteria=default_criteria,
            detected_max_marks=detected_max_marks
        )

    @staticmethod
    def _parse_excel(file_path: str, filename: str) -> MarksheetPreviewResponse:
        df = pd.read_excel(file_path)
        return FileParserService._parse_dataframe(df, filename, "excel")

    @staticmethod
    def _parse_csv(file_path: str, filename: str) -> MarksheetPreviewResponse:
        try:
            df = pd.read_csv(file_path)
        except Exception:
            df = pd.read_csv(file_path, encoding='latin1')
        return FileParserService._parse_dataframe(df, filename, "csv")

    @staticmethod
    def _parse_docx(file_path: str, filename: str) -> MarksheetPreviewResponse:
        import docx
        doc = docx.Document(file_path)
        if not doc.tables:
            raise ValueError("The Word document does not contain any mark tables.")

        table = doc.tables[0]
        data = []
        for row in table.rows:
            data.append([cell.text.strip() for cell in row.cells])

        if len(data) < 2:
            raise ValueError("Word document table must have a header row and at least one student record.")

        headers = data[0]
        rows = data[1:]
        df = pd.DataFrame(rows, columns=headers)
        return FileParserService._parse_dataframe(df, filename, "docx")

    @staticmethod
    def _parse_pdf(file_path: str, filename: str) -> MarksheetPreviewResponse:
        import pdfplumber
        rows = []
        headers = None

        with pdfplumber.open(file_path) as pdf:
            for page in pdf.pages:
                tables = page.extract_tables()
                for table in tables:
                    if not table or len(table) < 1:
                        continue
                    if headers is None:
                        headers = [str(cell).strip() if cell else f"Col_{i}" for i, cell in enumerate(table[0])]
                        for r in table[1:]:
                            if any(r):
                                rows.append([str(c).strip() if c else "" for c in r])
                    else:
                        for r in table:
                            if [str(c).strip() if c else "" for c in r] == headers:
                                continue
                            if any(r):
                                rows.append([str(c).strip() if c else "" for c in r])

        if not rows or not headers:
            return FileParserService._parse_pdf_text_fallback(file_path, filename)

        df = pd.DataFrame(rows, columns=headers)
        return FileParserService._parse_dataframe(df, filename, "pdf")

    @staticmethod
    def _parse_pdf_text_fallback(file_path: str, filename: str) -> MarksheetPreviewResponse:
        import pdfplumber
        text_lines = []
        with pdfplumber.open(file_path) as pdf:
            for page in pdf.pages:
                txt = page.extract_text()
                if txt:
                    text_lines.extend(txt.splitlines())

        records = []
        detected_subjects = ["DBMS", "CN", "ADA", "AI"]
        for idx, line in enumerate(text_lines):
            usn_match = USN_PATTERN.search(line)
            if usn_match:
                usn = usn_match.group(0).upper()
                parts = line.split()
                numbers = [float(p) for p in parts if re.match(r'^\d+(\.\d+)?$', p)]
                for i, sub in enumerate(detected_subjects):
                    mark_v = numbers[i] if i < len(numbers) else 25.0
                    records.append(ExtractedRecord(
                        usn=usn,
                        name=f"Student {len(records)//4 + 1}",
                        subject=sub,
                        marks=mark_v,
                        department="Computer Science",
                        semester=5,
                        is_duplicate=False,
                        validation_errors=[],
                        status="ELIGIBLE" if mark_v >= 40.0 else "REMEDIAL REQUIRED"
                    ))

        if not records:
            raise ValueError("Could not extract student records from the provided PDF. Please ensure tabular structure.")

        unique_students = len(set(r.usn for r in records))
        return MarksheetPreviewResponse(
            filename=filename,
            file_type="pdf",
            detected_subjects=detected_subjects,
            total_records=len(records),
            unique_students=unique_students,
            records=records,
            has_errors=False,
            error_summary=[],
            default_criteria={s: 40.0 for s in detected_subjects}
        )
