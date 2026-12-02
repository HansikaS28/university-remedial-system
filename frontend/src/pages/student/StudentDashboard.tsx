import React, { useState, useEffect } from 'react';
import { api } from '../../api/client';
import {
  User,
  Award,
  BookOpen,
  CheckCircle2,
  AlertTriangle,
  Calendar,
  ArrowRight,
  TrendingUp,
  Sparkles
} from 'lucide-react';
import { Link } from 'react-router-dom';

interface StudentReport {
  student_id: number;
  usn: string;
  name: string;
  department: string;
  semester: number;
  marks: Array<{
    subject_code: string;
    subject_name: string;
    marks_obtained: number;
    max_marks: number;
    min_criteria: number;
    status: string;
  }>;
  total_subjects: number;
  eligible_count: number;
  remedial_count: number;
  is_fully_eligible: boolean;
}

export const StudentDashboard: React.FC = () => {
  const [report, setReport] = useState<StudentReport | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchReport = async () => {
      try {
        const res = await api.get('/student/dashboard');
        setReport(res.data);
      } catch (err) {
        console.error('Failed to load student report', err);
      } finally {
        setLoading(false);
      }
    };
    fetchReport();
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96">
        <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-emerald-600"></div>
      </div>
    );
  }

  if (!report) {
    return (
      <div className="bg-white p-8 rounded-2xl border border-slate-200 text-center">
        <p className="text-slate-500 text-sm">No academic records found for this student account.</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Student Welcome Header */}
      <div className="bg-gradient-to-r from-slate-900 to-brand-950 text-white p-6 sm:p-8 rounded-2xl shadow-md border border-slate-800 flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div className="space-y-1">
          <div className="inline-flex items-center space-x-2 text-xs font-semibold uppercase tracking-wider text-emerald-400 bg-emerald-950/60 border border-emerald-800 px-3 py-1 rounded-full">
            <Sparkles className="w-3.5 h-3.5" />
            <span>Academic Performance Portal</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">Welcome, {report.name}</h1>
          <p className="text-sm text-slate-300">
            USN: <span className="font-mono font-bold text-white">{report.usn}</span> &bull; {report.department} (Semester {report.semester})
          </p>
        </div>

        <div>
          {report.is_fully_eligible ? (
            <div className="bg-emerald-500/20 border border-emerald-500/40 text-emerald-300 px-4 py-2.5 rounded-xl text-xs font-semibold flex items-center space-x-2 shadow">
              <CheckCircle2 className="w-5 h-5 text-emerald-400" />
              <span>Full Eligibility Achieved</span>
            </div>
          ) : (
            <div className="bg-red-500/20 border border-red-500/40 text-red-300 px-4 py-2.5 rounded-xl text-xs font-semibold flex items-center space-x-2 shadow">
              <AlertTriangle className="w-5 h-5 text-red-400" />
              <span>Remedial Support Required</span>
            </div>
          )}
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-5">
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm flex items-center space-x-4">
          <div className="p-3.5 rounded-xl bg-blue-50 text-blue-600">
            <BookOpen className="w-6 h-6" />
          </div>
          <div>
            <div className="text-2xl font-bold text-slate-900">{report.total_subjects}</div>
            <div className="text-xs font-medium text-slate-500">Evaluated Subjects</div>
          </div>
        </div>

        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm flex items-center space-x-4">
          <div className="p-3.5 rounded-xl bg-emerald-50 text-emerald-600">
            <CheckCircle2 className="w-6 h-6" />
          </div>
          <div>
            <div className="text-2xl font-bold text-emerald-600">{report.eligible_count}</div>
            <div className="text-xs font-medium text-slate-500">Eligible Subjects (Passed)</div>
          </div>
        </div>

        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm flex items-center space-x-4">
          <div className="p-3.5 rounded-xl bg-red-50 text-red-600">
            <AlertTriangle className="w-6 h-6" />
          </div>
          <div>
            <div className="text-2xl font-bold text-red-600">{report.remedial_count}</div>
            <div className="text-xs font-medium text-slate-500">Remedial Classes Assigned</div>
          </div>
        </div>
      </div>

      {/* Primary Status Banner */}
      {report.is_fully_eligible ? (
        <div className="bg-emerald-50 border-2 border-emerald-200 rounded-2xl p-6 shadow-sm flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="flex items-center space-x-4">
            <div className="p-3 rounded-xl bg-emerald-600 text-white">
              <Award className="w-8 h-8" />
            </div>
            <div>
              <h3 className="text-lg font-bold text-emerald-900">Congratulations! You are eligible in all subjects.</h3>
              <p className="text-xs text-emerald-700 mt-0.5">
                No remedial classes are assigned. You meet all minimum academic criteria for Semester {report.semester}.
              </p>
            </div>
          </div>
          <Link
            to="/student/marks"
            className="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold rounded-lg shadow transition flex items-center space-x-1"
          >
            <span>View Marks Report</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      ) : (
        <div className="bg-rose-50 border-2 border-rose-200 rounded-2xl p-6 shadow-sm flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="flex items-center space-x-4">
            <div className="p-3 rounded-xl bg-rose-600 text-white">
              <AlertTriangle className="w-8 h-8" />
            </div>
            <div>
              <h3 className="text-lg font-bold text-rose-900">
                Academic Intervention Notice: {report.remedial_count} Subject(s) Below Minimum Criteria
              </h3>
              <p className="text-xs text-rose-700 mt-0.5">
                Special remedial review sessions have been assigned to help you strengthen core concepts and pass course requirements.
              </p>
            </div>
          </div>
          <Link
            to="/student/schedule"
            className="px-5 py-2.5 bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold rounded-lg shadow transition flex items-center space-x-1.5 flex-shrink-0"
          >
            <Calendar className="w-4 h-4" />
            <span>View Remedial Schedule</span>
          </Link>
        </div>
      )}

      {/* Snapshot Table */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="p-5 border-b border-slate-200 flex justify-between items-center">
          <div>
            <h2 className="text-base font-bold text-slate-900">Course Marks Snapshot</h2>
            <p className="text-xs text-slate-500">Threshold: Minimum passing marks defined per course</p>
          </div>
          <Link to="/student/marks" className="text-xs font-bold text-brand-600 hover:text-brand-800 flex items-center space-x-1">
            <span>Detailed Table</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-600 uppercase font-semibold border-b border-slate-200">
              <tr>
                <th className="px-5 py-3">Course Code</th>
                <th className="px-5 py-3">Course Title</th>
                <th className="px-5 py-3 text-center">Marks Obtained</th>
                <th className="px-5 py-3 text-center">Minimum Threshold</th>
                <th className="px-5 py-3 text-center">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {report.marks.map((m) => {
                const isRem = m.status === 'REMEDIAL REQUIRED';
                return (
                  <tr key={m.subject_code} className="hover:bg-slate-50/70 transition">
                    <td className="px-5 py-3.5 font-mono font-bold text-slate-900">{m.subject_code}</td>
                    <td className="px-5 py-3.5 font-medium text-slate-800">{m.subject_name}</td>
                    <td className={`px-5 py-3.5 text-center font-bold ${isRem ? 'text-red-600' : 'text-emerald-700'}`}>
                      {m.marks_obtained} / {m.max_marks}
                    </td>
                    <td className="px-5 py-3.5 text-center text-slate-500 font-medium">
                      {m.min_criteria} marks
                    </td>
                    <td className="px-5 py-3.5 text-center whitespace-nowrap">
                      {isRem ? (
                        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-red-100 text-red-800 border border-red-200 shadow-sm">
                          <AlertTriangle className="w-3.5 h-3.5 text-red-600 shrink-0" aria-hidden="true" />
                          <span>REMEDIAL REQUIRED</span>
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-800 border border-emerald-200 shadow-sm">
                          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" aria-hidden="true" />
                          <span>ELIGIBLE</span>
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
