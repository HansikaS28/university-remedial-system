import React, { useEffect, useState } from 'react';
import { api } from '../../api/client';
import {
  Users,
  BookOpen,
  FileSpreadsheet,
  Search,
  Calendar,
  Clock,
  RotateCcw,
  Shield,
} from 'lucide-react';

interface ConsolidatedRecord {
  student_id: number;
  usn: string;
  student_name: string;
  department: string;
  semester: number;
  subject_id: number;
  subject_code: string;
  subject_name: string;
  marks_obtained: number;
  max_marks: number;
  min_criteria: number;
  deficit: number;
  teacher_id?: number | null;
  faculty_name: string;
  remedial_class_id?: number | null;
  session_date?: string | null;
  session_day: string;
  timing: string;
  classroom?: string | null;
  is_published: boolean;
}

interface ConsolidatedResponse {
  unique_student_count: number;
  total_remedial_assignments: number;
  records: ConsolidatedRecord[];
  filter_options: {
    faculties?: string[];
    subjects?: Array<{ code: string; name: string }>;
    dates?: string[];
  };
}

export const ConsolidatedRemedialList: React.FC = () => {
  const [data, setData] = useState<ConsolidatedResponse | null>(null);
  const [search, setSearch] = useState('');
  const [facultyFilter, setFacultyFilter] = useState('');
  const [subjectFilter, setSubjectFilter] = useState('');
  const [studentFilter, setStudentFilter] = useState('');
  const [dateFilter, setDateFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);

  const buildQueryParams = () => {
    const params = new URLSearchParams();
    params.append('semester', '5');
    if (search.trim()) params.append('search', search.trim());
    if (facultyFilter) params.append('faculty', facultyFilter);
    if (subjectFilter) params.append('subject', subjectFilter);
    if (studentFilter.trim()) params.append('student', studentFilter.trim());
    if (dateFilter) params.append('date', dateFilter);
    return params.toString();
  };

  useEffect(() => {
    const fetchConsolidated = async () => {
      setLoading(true);
      try {
        const res = await api.get(`/admin/remedial-list?${buildQueryParams()}`);
        setData(res.data);
      } catch (err) {
        console.error('Failed to load consolidated university remedial list', err);
      } finally {
        setLoading(false);
      }
    };
    fetchConsolidated();
  }, [search, facultyFilter, subjectFilter, studentFilter, dateFilter]);

  const handleExportExcel = async () => {
    setExporting(true);
    try {
      const res = await api.get(`/admin/remedial-list/export/excel?${buildQueryParams()}`, {
        responseType: 'blob',
      });
      const blob = new Blob([res.data], {
        type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      });
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'University_Consolidated_Remedial_List.xlsx';
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      window.URL.revokeObjectURL(url);
    } catch (err) {
      console.error('Excel export failed', err);
    } finally {
      setExporting(false);
    }
  };

  const resetFilters = () => {
    setSearch('');
    setFacultyFilter('');
    setSubjectFilter('');
    setStudentFilter('');
    setDateFilter('');
  };

  return (
    <div className="space-y-6">
      <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200 flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div>
          <div className="inline-flex items-center space-x-1.5 text-xs font-semibold text-purple-700 bg-purple-50 border border-purple-200 px-2.5 py-0.5 rounded-full mb-2">
            <Shield className="w-3.5 h-3.5" />
            <span>University-Wide Consolidation</span>
          </div>
          <h1 className="text-2xl font-bold text-slate-900">Consolidated University Remedial List</h1>
          <p className="text-sm text-slate-500 mt-1">
            Combined subject-wise remedial assignments across every teacher with timetable details and Excel export.
          </p>
        </div>

        <button
          type="button"
          disabled={exporting}
          onClick={handleExportExcel}
          className="inline-flex items-center space-x-1.5 px-4 py-2.5 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold rounded-lg shadow-sm transition disabled:opacity-50"
        >
          <FileSpreadsheet className="w-4 h-4" />
          <span>{exporting ? 'Exporting...' : 'Export Excel (.xlsx)'}</span>
        </button>
      </div>

      {/* Distinct KPI Cards for Unique Students vs Total Subject Assignments */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex items-center space-x-4">
          <div className="p-3.5 bg-indigo-50 text-indigo-600 rounded-xl">
            <Users className="w-6 h-6" />
          </div>
          <div>
            <div className="text-2xl font-extrabold text-slate-900">{data?.unique_student_count ?? 0}</div>
            <div className="text-xs font-semibold text-slate-500">Unique Remedial Students</div>
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex items-center space-x-4">
          <div className="p-3.5 bg-rose-50 text-rose-600 rounded-xl">
            <BookOpen className="w-6 h-6" />
          </div>
          <div>
            <div className="text-2xl font-extrabold text-rose-700">{data?.total_remedial_assignments ?? 0}</div>
            <div className="text-xs font-semibold text-slate-500">Total Subject-Wise Remedial Assignments</div>
          </div>
        </div>
      </div>

      {/* Filters Card */}
      <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-sm space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 text-xs">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search any keyword..."
              className="w-full pl-9 pr-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
            />
          </div>

          <select
            aria-label="Filter by faculty"
            value={facultyFilter}
            onChange={(e) => setFacultyFilter(e.target.value)}
            className="px-3 py-2 border border-slate-300 rounded-lg text-slate-700 focus:outline-none focus:ring-2 focus:ring-brand-500"
          >
            <option value="">All Faculty</option>
            {(data?.filter_options?.faculties || []).map((fac) => (
              <option key={fac} value={fac}>
                {fac}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by subject"
            value={subjectFilter}
            onChange={(e) => setSubjectFilter(e.target.value)}
            className="px-3 py-2 border border-slate-300 rounded-lg text-slate-700 focus:outline-none focus:ring-2 focus:ring-brand-500"
          >
            <option value="">All Subjects</option>
            {(data?.filter_options?.subjects || []).map((s) => (
              <option key={s.code} value={s.code}>
                {s.code} - {s.name}
              </option>
            ))}
          </select>

          <input
            type="text"
            aria-label="Filter by student"
            value={studentFilter}
            onChange={(e) => setStudentFilter(e.target.value)}
            placeholder="Filter Student / USN..."
            className="px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
          />

          <div className="flex items-center space-x-2">
            <input
              type="date"
              aria-label="Filter by remedial date"
              value={dateFilter}
              onChange={(e) => setDateFilter(e.target.value)}
              className="flex-1 px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
            />
            {(search || facultyFilter || subjectFilter || studentFilter || dateFilter) && (
              <button
                type="button"
                onClick={resetFilters}
                title="Clear all filters"
                className="p-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg transition"
              >
                <RotateCcw className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Consolidated Table */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-600 uppercase font-semibold border-b border-slate-200">
              <tr>
                <th className="px-5 py-3.5">USN</th>
                <th className="px-5 py-3.5">Student Name</th>
                <th className="px-5 py-3.5">Subject</th>
                <th className="px-5 py-3.5 text-center">Marks / Pass</th>
                <th className="px-5 py-3.5">Faculty Name</th>
                <th className="px-5 py-3.5">Remedial Date</th>
                <th className="px-5 py-3.5">Day</th>
                <th className="px-5 py-3.5">Timing</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-5 py-12 text-center text-slate-400">
                    Loading consolidated university remedial records...
                  </td>
                </tr>
              ) : !data || data.records.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-5 py-12 text-center text-slate-400">
                    No consolidated remedial assignments match your current filters.
                  </td>
                </tr>
              ) : (
                data.records.map((r, idx) => (
                  <tr key={`${r.student_id}-${r.subject_id}-${idx}`} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3.5 font-mono font-bold text-slate-900 whitespace-nowrap">{r.usn}</td>
                    <td className="px-5 py-3.5 font-semibold text-slate-800 whitespace-nowrap">{r.student_name}</td>
                    <td className="px-5 py-3.5 whitespace-nowrap">
                      <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200 font-bold text-slate-800 mr-1.5">
                        {r.subject_code}
                      </span>
                      <span className="text-slate-500">{r.subject_name}</span>
                    </td>
                    <td className="px-5 py-3.5 text-center whitespace-nowrap">
                      <span className="font-mono font-bold text-red-600">
                        {r.marks_obtained}/{r.max_marks}
                      </span>
                      <span className="text-slate-400 ml-1">(Min {r.min_criteria})</span>
                    </td>
                    <td className="px-5 py-3.5 font-medium text-slate-700 whitespace-nowrap">{r.faculty_name}</td>
                    <td className="px-5 py-3.5 whitespace-nowrap">
                      {r.session_date ? (
                        <span className="inline-flex items-center space-x-1 font-medium text-slate-800">
                          <Calendar className="w-3.5 h-3.5 text-slate-400" />
                          <span>{r.session_date}</span>
                        </span>
                      ) : (
                        <span className="text-amber-700 font-medium">Not Scheduled</span>
                      )}
                    </td>
                    <td className="px-5 py-3.5 text-slate-600 whitespace-nowrap">{r.session_day}</td>
                    <td className="px-5 py-3.5 whitespace-nowrap">
                      {r.session_date ? (
                        <span className="inline-flex items-center space-x-1 font-mono text-slate-700">
                          <Clock className="w-3.5 h-3.5 text-slate-400" />
                          <span>{r.timing}</span>
                        </span>
                      ) : (
                        <span className="text-slate-400">-</span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
