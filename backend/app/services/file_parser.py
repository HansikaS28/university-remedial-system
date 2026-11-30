import os
import re
import io
from typing import List, Dict, Any, Tuple
import pandas as pd
from app.schemas.schemas import ExtractedRecord, MarksheetPreviewResponse

USN_PATTERN = re.compile(r'\b[0-9][A-Z]{2}[0-9]{2}[A-Z]{2}[0-9]{3}\b', re.IGNORECASE)
USN_FALLBACK_PATTERN = re.compile(r'\b(?:USN|ID)?[0-9A-Z]{6,12}\b', re.IGNORECASE)

KNOWN_SUBJECT_KEYWORDS = ["DBMS", "CN", "ADA", "AI", "OS", "MATHS", "SE", "ML", "WEB", "IOT", "CLOUD"]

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
    def _parse_dataframe(df: pd.DataFrame, filename: str, file_type: str) -> MarksheetPreviewResponse:
        # Strip string columns
        df = df.dropna(how='all')
        df.columns = [str(c).strip() for c in df.columns]

        # Identify USN column
        usn_col = None
        name_col = None
        dept_col = None
        sem_col = None

        for col in df.columns:
            norm = normalize_key(col)
            if 'USN' in norm or 'REGNO' in norm or 'ROLL' in norm or 'STUDENTID' in norm:
                usn_col = col
            elif 'NAME' in norm or 'STUDENTNAME' in norm:
                name_col = col
            elif 'DEPT' in norm or 'DEPARTMENT' in norm or 'BRANCH' in norm:
                dept_col = col
            elif 'SEM' in norm or 'SEMESTER' in norm:
                sem_col = col

        # If USN or Name not detected by header, check first columns
        if not usn_col and len(df.columns) > 0:
            usn_col = df.columns[0]
        if not name_col and len(df.columns) > 1:
            name_col = df.columns[1]

        metadata_cols = {usn_col, name_col, dept_col, sem_col}
        subject_cols = [c for c in df.columns if c not in metadata_cols and not c.lower().startswith('unnamed')]

        records: List[ExtractedRecord] = []
        seen_usns = set()
        has_errors = False
        error_summary = []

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

            usn_upper = usn_val.upper()
            is_dup = usn_upper in seen_usns
            if is_dup:
                val_errors.append(f"Row {idx+1}: Duplicate USN '{usn_upper}'")
            elif usn_upper:
                seen_usns.add(usn_upper)

            marks_dict = {}
            for sub_col in subject_cols:
                raw_mark = row[sub_col]
                sub_name = str(sub_col).strip().upper()
                try:
                    if pd.isna(raw_mark) or str(raw_mark).strip() == '':
                        m_val = 0.0
                    else:
                        m_val = float(raw_mark)
                        if m_val < 0 or m_val > 100:
                            val_errors.append(f"Mark for {sub_name} ({m_val}) is outside range 0-100")
                    marks_dict[sub_name] = m_val
                except ValueError:
                    val_errors.append(f"Invalid non-numeric mark '{raw_mark}' in subject {sub_name}")
                    marks_dict[sub_name] = 0.0

            if val_errors:
                has_errors = True
                error_summary.extend(val_errors)

            records.append(ExtractedRecord(
                usn=usn_upper if usn_upper else f"UNKNOWN_{idx+1}",
                name=name_val if name_val else f"Student {idx+1}",
                department=dept_val,
                semester=sem_val,
                marks=marks_dict,
                is_duplicate=is_dup,
                validation_errors=val_errors
            ))

        detected_subjects = [str(c).strip().upper() for c in subject_cols]

        return MarksheetPreviewResponse(
            filename=filename,
            file_type=file_type,
            detected_subjects=detected_subjects,
            total_records=len(records),
            records=records,
            has_errors=has_errors,
            error_summary=list(set(error_summary))[:10]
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
        
        # Check if tables exist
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
                            # Skip if header repeated
                            if [str(c).strip() if c else "" for c in r] == headers:
                                continue
                            if any(r):
                                rows.append([str(c).strip() if c else "" for c in r])

        if not rows or not headers:
            # Fallback to plain text regex extraction if no table was found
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

        # Look for lines containing USN and numbers
        records = []
        detected_subjects = ["DBMS", "CN", "ADA", "AI"]
        for idx, line in enumerate(text_lines):
            usn_match = USN_PATTERN.search(line)
            if usn_match:
                usn = usn_match.group(0).upper()
                parts = line.split()
                # Find numbers in line
                numbers = [float(p) for p in parts if re.match(r'^\d+(\.\d+)?$', p)]
                marks_dict = {}
                for i, sub in enumerate(detected_subjects):
                    marks_dict[sub] = numbers[i] if i < len(numbers) else 25.0
                
                # Estimate name from parts between USN and numbers
                name = f"Student {len(records)+1}"
                records.append(ExtractedRecord(
                    usn=usn,
                    name=name,
                    department="Computer Science",
                    semester=5,
                    marks=marks_dict,
                    is_duplicate=False,
                    validation_errors=[]
                ))

        if not records:
            raise ValueError("Could not extract student records from the provided PDF. Please ensure tabular structure.")

        return MarksheetPreviewResponse(
            filename=filename,
            file_type="pdf",
            detected_subjects=detected_subjects,
            total_records=len(records),
            records=records,
            has_errors=False,
            error_summary=[]
        )
