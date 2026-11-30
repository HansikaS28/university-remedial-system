# Automated Student Performance Analysis and Remedial Class Management System

[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/Frontend-React%20%7C%20Vite%20%7C%20TypeScript-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![Tailwind CSS](https://img.shields.io/badge/Styling-Tailwind%20CSS-38B2AC?logo=tailwind-css&logoColor=white)](https://tailwindcss.com/)
[![SQLite / PostgreSQL](https://img.shields.io/badge/Database-SQLAlchemy%20ORM-red?logo=sqlite&logoColor=white)](https://www.sqlalchemy.org/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

An enterprise-grade, full-stack university academic intervention platform designed to automate student mark analysis, evaluate passing eligibility against configurable course criteria, automatically segregate learners into remedial streams, and manage faculty timetable scheduling with conflict detection.

---

## Table of Contents
1. [Project Overview](#1-project-overview)
2. [Key Features](#2-key-features)
   - [Teacher Module](#a-teacher--administrator-module)
   - [Student Module](#b-student-module)
3. [System Architecture](#3-system-architecture)
4. [Database Design & Schema](#4-database-design--schema)
5. [Technology Stack](#5-technology-stack)
6. [Quick Start & Setup Instructions](#6-quick-start--setup-instructions)
   - [Prerequisites](#prerequisites)
   - [Backend Setup](#backend-setup)
   - [Frontend Setup](#frontend-setup)
7. [Default Demo Credentials](#7-default-demo-credentials)
8. [API Endpoints Reference](#8-api-endpoints-reference)
9. [Automated Testing](#9-automated-testing)
10. [Sample Files & Multi-Format Ingestion](#10-sample-files--multi-format-ingestion)

---

## 1. Project Overview

Universities manage thousands of student examination records each academic semester. Manually verifying course pass marks, segregating students requiring remedial intervention, notifying individual students privately, and scheduling non-overlapping remedial sessions is labor-intensive and prone to human error.

This centralized web application automates:
1. **Multi-format Marksheet Ingestion**: Upload marks in **Excel (.xlsx, .xls)**, **CSV (.csv)**, **Word (.docx)**, and **PDF (.pdf)** formats.
2. **Extraction Preview & Inline Correction**: Extracted student USNs, names, and subject scores are displayed in an interactive verification grid before database commit, flagging duplicates and invalid scores.
3. **Dynamic Eligibility Criteria**: Define passing thresholds (e.g., DBMS: 20/50, CN: 20/50, ADA: 20/50, AI: 20/50) per course and semester.
4. **Automated Student Segregation**: Evaluates `student_marks >= minimum_required_marks ? ELIGIBLE : REMEDIAL REQUIRED` per subject. Generates subject-wise remedial rosters where multi-subject remedial students appear across all relevant rosters.
5. **Conflict-Free Timetable Scheduling**: Allows faculty to schedule remedial sessions with real-time room conflict and faculty overlap warnings.
6. **Strict Role-Based Student Portal**: Students log in securely using their University Seat Number (USN), accessing exclusively their own marks, eligibility badges, and published remedial timetables.

---

## 2. Key Features

### A. Teacher / Administrator Module
- **Secure JWT Authentication**: Role-based access control protecting all faculty endpoints.
- **Marksheet Upload & Preview Grid**:
  - Ingests `.xlsx`, `.xls`, `.csv`, `.docx`, and `.pdf`.
  - Extracts student USN, name, course names, and marks obtained.
  - Interactive preview table allows teachers to correct OCR or parsing anomalies inline.
  - Proactive duplicate USN detection and score range boundary validation.
- **Configurable Criteria Engine**:
  - Customize passing thresholds per subject and semester.
  - Updating criteria triggers instant recalculation of student eligibility across the database.
- **Subject-Wise Remedial Rosters**:
  - Filter by specific subject or inspect the master multi-course remedial roster.
  - Shows student USN, name, marks, threshold, and score deficit (`-X marks`).
  - **1-Click Export to Excel (.xlsx)** and **Official University PDF Report**.
- **Timetable Management & Conflict Engine**:
  - Create and edit remedial classes (Subject, Date, Time slot, Faculty, Room, Instructions).
  - **Live conflict detection**: Warns teachers if the room or faculty is already booked for an overlapping time slot.
  - **Publish/Unpublish Toggle**: Draft schedules remain private; only published schedules become visible to students.

### B. Student Module
- **USN-Mapped Authentication**: Students log in using their unique USN (e.g. `1AB23CS001`) and secure password.
- **Academic Performance Dashboard**:
  - Summary metrics: Total subjects, Eligible subjects (passed), Remedial subjects assigned.
  - Dynamic status banner: Congratulates fully eligible students or issues an intervention notice.
- **Course-Wise Marks Table**:
  - Detailed breakdown of score vs passing criteria.
  - **Color-Coded Badges**: <span style="color:green;font-weight:bold;">Eligible (Green)</span> and <span style="color:red;font-weight:bold;">Remedial Required (Red)</span>.
  - Progress bar visualizing percentage scored.
- **Personal Remedial Timetable**:
  - Displays published remedial sessions for the student's remedial courses.
  - Shows date, time, assigned faculty, classroom number, and special instructions.
  - For fully eligible students: Displays *"Congratulations! You are eligible in all subjects. No remedial classes are assigned."*

---

## 3. System Architecture

```
+-------------------------------------------------------------------------+
|                              FRONTEND                                   |
|   React 18 + Vite + TypeScript + Tailwind CSS + Lucide Icons + Recharts |
+--------------------+-------------------------------+--------------------+
                     |                               |
                     | Axios (JWT Bearer Token)      |
                     v                               v
+-------------------------------------------------------------------------+
|                               BACKEND                                   |
|                      FastAPI (Python 3.13) REST APIs                    |
+--------------------+-------------------------------+--------------------+
|  • Auth & RBAC     |  • File Parsers               | • Analytics        |
|  • Timetable Engine|    (Excel, CSV, Word, PDF)    | • Export Services  |
|  • Segregation     |  • Real-time Conflict Engine  |   (Excel, PDF)     |
+--------------------+-------------------------------+--------------------+
                                     |
                                     v SQLAlchemy ORM
+-------------------------------------------------------------------------+
|                              DATABASE                                   |
|               SQLite (Local Development) / PostgreSQL (Production)      |
|  users • teachers • students • subjects • criteria • marks • schedules  |
+-------------------------------------------------------------------------+
```

---

## 4. Database Design & Schema

The relational database is fully normalized with cascade constraints:

1. **`users`**: Authentication credentials (`id`, `username`, `email`, `hashed_password`, `role`: `TEACHER` | `STUDENT`, `is_active`, `created_at`).
2. **`teachers`**: Faculty profile (`id`, `user_id` FK, `name`, `department`, `employee_id`).
3. **`students`**: Student profile (`id`, `user_id` FK, `usn` UNIQUE INDEX, `name`, `department`, `semester`, `email`).
4. **`subjects`**: Course catalog (`id`, `code` UNIQUE, `name`, `department`, `semester`).
5. **`eligibility_criteria`**: Passing thresholds (`id`, `subject_id` FK, `semester`, `min_marks`, `max_marks`). Unique constraint on `(subject_id, semester)`.
6. **`marksheet_uploads`**: Upload history (`id`, `filename`, `file_type`, `uploaded_by_teacher_id` FK, `total_records`, `upload_date`).
7. **`student_marks`**: Academic marks (`id`, `student_id` FK, `subject_id` FK, `marks_obtained`, `max_marks`, `status`: `ELIGIBLE` | `REMEDIAL REQUIRED`). Unique constraint on `(student_id, subject_id)`.
8. **`remedial_classes`**: Remedial timetables (`id`, `subject_id` FK, `teacher_id` FK, `faculty_name`, `session_date`, `start_time`, `end_time`, `classroom`, `additional_instructions`, `is_published`).
9. **`remedial_enrollments`**: Student attendance mapping (`id`, `remedial_class_id` FK, `student_id` FK, `attendance_status`).

---

## 5. Technology Stack

- **Frontend**:
  - React 18.3 & Vite 6
  - TypeScript 5.6
  - Tailwind CSS 3.4
  - Lucide React Icons
  - React Router DOM 6.28
  - Axios 1.7
  - Recharts 2.14
- **Backend**:
  - Python 3.13
  - FastAPI 0.115
  - Uvicorn 0.34
  - Pydantic v2 & Pydantic-Settings
  - SQLAlchemy 2.0 ORM
  - PyJWT & Bcrypt
- **File Processing**:
  - Pandas 2.2 & OpenPyXL 3.1 (Excel & CSV)
  - Python-docx 1.1 (Word documents)
  - PDFPlumber 0.11 & PyPDF 5.1 (PDF mark extraction)
  - ReportLab 4.2 (High-resolution PDF report generation)
- **Database**:
  - SQLite (out-of-the-box local development)
  - PostgreSQL supported via `DATABASE_URL` environment variable

---

## 6. Quick Start & Setup Instructions

### Prerequisites
- **Python**: Version 3.10+ (tested on Python 3.13)
- **Node.js**: Version 18+ or 20+
- **Git**

### Backend Setup
1. Open a terminal and navigate to the project directory:
   ```bash
   cd University-Remedial-System/backend
   ```
2. (Optional) Create and activate a Python virtual environment:
   ```bash
   python -m venv venv
   # On Windows:
   venv\Scripts\activate
   # On macOS/Linux:
   source venv/bin/activate
   ```
3. Install backend dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Start the FastAPI backend server:
   ```bash
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
   ```
   *The database is automatically initialized and seeded with demo data on first startup.*
   - Interactive API Swagger Docs: [http://127.0.0.1:8000/api/v1/docs](http://127.0.0.1:8000/api/v1/docs)

### Frontend Setup
1. In a separate terminal, navigate to the `frontend` directory:
   ```bash
   cd University-Remedial-System/frontend
   ```
2. Install npm packages:
   ```bash
   npm install
   ```
3. Start the Vite development server:
   ```bash
   npm run dev
   ```
4. Open your browser and navigate to:
   ```
   http://localhost:5173
   ```

---

## 7. Default Demo Credentials

The application is pre-seeded with realistic academic accounts for instant evaluation:

| Role | Username / USN | Password | Description |
| :--- | :--- | :--- | :--- |
| **Teacher / Admin** | `teacher` | `teacher@123` | Prof. Rajesh Sharma (Faculty Portal) |
| **Student (Remedial)** | `1AB23CS001` | `1ab23cs001@123` | **Rahul**: DBMS: 18 (Remedial), CN: 25 (Pass), ADA: 16 (Remedial), AI: 28 (Pass) |
| **Student (All Eligible)** | `1AB23CS002` | `1ab23cs002@123` | **Priya Patel**: All subjects &ge; 35 marks (Displays Congratulations banner) |
| **Student (Remedial)** | `1AB23CS003` | `1ab23cs003@123` | **Amit Kumar**: DBMS: 15, CN: 14, ADA: 19, AI: 22 |
| **Student (Remedial)** | `1AB23CS004` | `1ab23cs004@123` | **Sneha Roy**: CN: 17 (Remedial Required) |
| **Student (Remedial)** | `1AB23CS005` | `1ab23cs005@123` | **Vikram Singh**: DBMS: 12, ADA: 11, AI: 18 |

*Note: Quick-fill buttons are provided directly on the Login page for 1-click credential population.*

---

## 8. API Endpoints Reference

### Authentication
- `POST /api/v1/auth/login`: Authenticate teacher or student; returns JWT bearer token.
- `GET /api/v1/auth/me`: Returns profile details of the authenticated user.

### Teacher Module
- `GET /api/v1/teacher/dashboard`: Overall analytics, student counts, and subject breakdowns.
- `GET /api/v1/teacher/students`: Search students by USN/name, filter by subject or eligibility status.
- `POST /api/v1/teacher/upload-marksheet`: Uploads `.xlsx`, `.csv`, `.docx`, or `.pdf` and returns extraction preview.
- `POST /api/v1/teacher/confirm-marksheet`: Confirms reviewed data, applies criteria, and segregates students.
- `GET /api/v1/teacher/criteria`: Retrieves passing thresholds per subject and semester.
- `PUT /api/v1/teacher/criteria`: Updates passing thresholds and dynamically re-evaluates all marks.
- `GET /api/v1/teacher/remedial-lists`: Retrieves subject-wise remedial rosters.
- `GET /api/v1/teacher/export/excel`: Streams an `.xlsx` workbook of remedial rosters.
- `GET /api/v1/teacher/export/pdf`: Streams an official, formatted `.pdf` remedial roster.

### Timetable & Remedial Schedules
- `GET /api/v1/timetable`: Lists schedules (teachers see all; students see published schedules for their enrolled subjects).
- `POST /api/v1/timetable`: Creates a remedial session (checks for room and faculty overlaps).
- `POST /api/v1/timetable/check-conflicts`: Real-time conflict validation endpoint.
- `PUT /api/v1/timetable/{id}`: Updates an existing session.
- `POST /api/v1/timetable/{id}/publish`: Toggles public visibility of a schedule.
- `DELETE /api/v1/timetable/{id}`: Deletes a schedule.

### Student Module
- `GET /api/v1/student/dashboard`: Student summary report (total, eligible, remedial counts).
- `GET /api/v1/student/marks`: Detailed course-wise marks and eligibility status.
- `GET /api/v1/student/schedule`: Published remedial sessions for the student's remedial subjects.

---

## 9. Automated Testing

A comprehensive integration test suite verifies all system functionality:
- Teacher and student authentication
- Invalid password rejection
- Threshold calculation (`>= 20: ELIGIBLE`, `< 20: REMEDIAL REQUIRED`)
- Multi-subject remedial student distribution
- Timetable conflict detection (Room and Faculty overlaps)
- File parsers for all 4 formats (Excel, CSV, Word, PDF)
- Student schedule visibility restrictions (Draft sessions concealed)

To execute the test suite:
```bash
python backend/test_suite.py
```

Output:
```
============================================================
RUNNING COMPREHENSIVE BACKEND & BUSINESS LOGIC TEST SUITE
============================================================
✔ [TEST 1] Teacher Authentication Passed
✔ [TEST 2] Student Authentication (USN Mapped) Passed
✔ [TEST 3] Security Rejection on Invalid Password Passed
✔ [TEST 4] Marks Segregation Logic (>=20: Eligible, <20: Remedial) Passed
✔ [TEST 5] Subject-wise Remedial List Generation Passed
✔ [TEST 6] Student Academic Dashboard (Rahul) Passed
✔ [TEST 7] Fully Eligible Student Status (Priya) Passed
✔ [TEST 8] Student Remedial Schedule Visibility & Draft Filtering Passed
✔ [TEST 9] Timetable Conflict Detection Engine (Room & Faculty) Passed
✔ [TEST 10] Marksheet Parsers across all 4 file formats (Excel, CSV, Word, PDF) Passed
✔ [TEST 11] Teacher Analytics & Dashboard Reporting API Passed
============================================================
TEST SUITE COMPLETE: 11/11 TESTS PASSED (100% SUCCESS)
============================================================
```

---

## 10. Sample Files & Multi-Format Ingestion

Ready-to-use sample marksheet documents have been pre-generated in `backend/sample_files/`:
1. `sample_marksheet.xlsx`
2. `sample_marksheet.csv`
3. `sample_marksheet.docx`
4. `sample_marksheet.pdf`

Teachers can upload any of these files directly via the **Upload Marksheet** interface to test the complete extraction, inline correction, and segregation workflow.
