# System Architecture & Technical Specifications

This document outlines the architecture, data models, segregation logic, and conflict detection algorithms of the **Automated Student Performance Analysis and Remedial Class Management System**.

---

## 1. High-Level Architectural Flow

```
[Teacher / Faculty]
       |
       | 1. Uploads Marksheet (.xlsx, .csv, .docx, .pdf)
       v
+-------------------------------+
|  Multi-Format File Parser     | ---> Regex & Tabular Tokenizer
+-------------------------------+
       |
       | 2. Extracted Records Preview
       v
[Interactive Verification Grid]
       |
       | 3. Set Criteria & Confirm
       v
+-------------------------------+
|   Marks Segregation Engine    | ---> If marks >= min_marks: ELIGIBLE
+-------------------------------+       Else: REMEDIAL REQUIRED
       |
       | 4. Stores Normalized Records
       v
+-------------------------------+
|     Relational Database       |
+-------------------------------+
       ^
       | 5. Logs in with USN
       | 6. Views Marks & Published Remedial Timetable
       |
[Enrolled Student]
```

---

## 2. Dynamic Marksheet Parsing Pipeline

The system supports four distinct marksheet file formats using specialized extraction handlers:

1. **Excel (`.xlsx`, `.xls`)**: Parsed via Pandas & OpenPyXL. Dynamically scans headers for USN aliases (`USN`, `REGNO`, `ROLL`, `STUDENTID`), student names, and individual course codes.
2. **CSV (`.csv`)**: Handled via Pandas with dual-encoding fallbacks (`utf-8` and `latin1`).
3. **Word Documents (`.docx`)**: Parsed via `python-docx`. Locates marks tables, reads header rows, and extracts tabular student records.
4. **PDF Marksheets (`.pdf`)**:
   - Primary: Uses `pdfplumber` to extract vector table layouts.
   - Fallback: Uses regex pattern matching (`USN_PATTERN = r'\b[0-9][A-Z]{2}[0-9]{2}[A-Z]{2}[0-9]{3}\b'`) to parse raw text lines into structured student records.

---

## 3. Student Segregation Algorithm

The evaluation logic operates per student and per course:

$$\text{Status}(s, c) = \begin{cases} \text{ELIGIBLE}, & \text{if } \text{Marks}(s, c) \ge \text{MinMarks}(c, \text{sem}) \\ \text{REMEDIAL REQUIRED}, & \text{otherwise} \end{cases}$$

$$\text{Deficit}(s, c) = \max\Big(0, \text{MinMarks}(c, \text{sem}) - \text{Marks}(s, c)\Big)$$

- Students failing in multiple subjects are enrolled across all corresponding subject-wise remedial rosters.
- Updating subject criteria via the API immediately re-triggers this calculation across all historical student records.

---

## 4. Timetable Conflict Detection Algorithm

To prevent double-booking of physical classrooms and faculty members:

Let $S_1 = (D_1, T_{1,\text{start}}, T_{1,\text{end}}, R_1, F_1)$ and $S_2 = (D_2, T_{2,\text{start}}, T_{2,\text{end}}, R_2, F_2)$.

A collision occurs if and only if:
1. **Date matches**: $D_1 = D_2$
2. **Time intervals overlap**: $T_{1,\text{start}} < T_{2,\text{end}} \land T_{2,\text{start}} < T_{1,\text{end}}$
3. **Resource contention**:
   - $R_1 = R_2 \implies$ **`ROOM_CONFLICT`**
   - $F_1 = F_2 \implies$ **`FACULTY_CONFLICT`**

The engine issues descriptive conflict warnings in real time and enforces override confirmations if desired.

---

## 5. Security & Privacy Model

- **Password Security**: Salted hashes generated with `bcrypt` (12 rounds).
- **Session Tokens**: Cryptographically signed JSON Web Tokens (`HS256`) containing subject identifier and user role.
- **Access Boundary**:
  - `TEACHER`: Unrestricted access to class-wide analytics, uploads, roster downloads, and schedule management.
  - `STUDENT`: Queries are restricted to the student's own `user_id`. Students can never inspect or enumerate peers' academic records or unapproved draft schedules.
