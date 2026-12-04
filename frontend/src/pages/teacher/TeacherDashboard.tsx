import React, { useState, useEffect } from 'react';
import { api } from '../../api/client';
import {
  Users,
  CheckCircle,
  AlertTriangle,
  BookOpen,
  Search,
  Filter,
  FileSpreadsheet,
  FileText,
  Upload,
  ArrowUpRight,
  TrendingDown,
  Clock,
  KeyRound,
  Copy,
  X
} from 'lucide-react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer
} from 'recharts';
import { Link } from 'react-router-dom';

interface DashboardStats {
  total_students: number;
  eligible_students: number;
  remedial_students: number;
  total_subjects: number;
  subject_breakdown: Array<{
    subject_code: string;
    subject_name: string;
    min_criteria: number;
    total_students: number;
    remedial_count: number;
    eligible_count: number;
    remedial_percentage: number;
  }>;
  recent_uploads: Array<{
    id: number;
    filename: string;
    file_type: string;
    upload_date: string;
    total_records: number;
    status: string;
  }>;
  assigned_classes?: Array<{
    id: number;
    subject_code: string;
    subject_name: string;
    faculty_name: string;
    session_date: string;
    session_day?: string;
    start_time: string;
    end_time: string;
    classroom: string;
    room_number?: string;
    is_published: boolean;
    enrolled_student_count: number;
  }>;
}

interface StudentRecord {
  id: number;
  usn: string;
  name: string;
  department: string;
  semester: number;
  marks: Array<{
    subject_code: string;
    subject_name: string;
    marks_obtained: number;
    max_marks: number;
    status: string;
  }>;
  remedial_count: number;
  is_eligible: boolean;
  has_account?: boolean;
  account_username?: string | null;
  must_change_password?: boolean;
}

interface ResetCredentialModalData {
  student_id: number;
  usn: string;
  name: string;
  username: string;
  temporary_password: string;
  message: string;
}

// Unified eligibility checker to guarantee badge count and subject tag color never disagree
export const isSubjectRemedial = (status?: string): boolean => status === 'REMEDIAL REQUIRED';

export const TeacherDashboard: React.FC = () => {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [students, setStudents] = useState<StudentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [selectedSubject, setSelectedSubject] = useState('');
  const [selectedStatus, setSelectedStatus] = useState('');
  const [resettingId, setResettingId] = useState<number | null>(null);
  const [resetModal, setResetModal] = useState<ResetCredentialModalData | null>(null);
  const [copiedReset, setCopiedReset] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const fetchDashboardData = async () => {
    setLoading(true);
    try {
      const statsRes = await api.get('/teacher/dashboard?semester=5');
      setStats(statsRes.data);

      const params = new URLSearchParams();
      params.append('semester', '5');
      if (search) params.append('search', search);
      if (selectedSubject) params.append('subject', selectedSubject);
      if (selectedStatus) params.append('status', selectedStatus);

      const studentsRes = await api.get(`/teacher/students?${params.toString()}`);
      setStudents(studentsRes.data);
    } catch (err) {
      console.error('Failed to load teacher dashboard', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDashboardData();
  }, [search, selectedSubject, selectedStatus]);

  const handleResetStudentPassword = async (student: StudentRecord) => {
    setResettingId(student.id);
    setActionError(null);
    setCopiedReset(false);
    try {
      const res = await api.post(`/teacher/students/${student.id}/reset-password`);
      setResetModal(res.data);
      setStudents((prev) =>
        prev.map((s) =>
          s.id === student.id ? { ...s, has_account: true, must_change_password: true } : s
        )
      );
    } catch (err: any) {
      setActionError(err.response?.data?.detail || `Failed to reset password for ${student.usn}`);
    } finally {
      setResettingId(null);
    }
  };

  const handleCopyResetCredential = async () => {
    if (!resetModal) return;
    try {
      await navigator.clipboard.writeText(
        `USN: ${resetModal.username}\nTemporary Password: ${resetModal.temporary_password}`
      );
      setCopiedReset(true);
      setTimeout(() => setCopiedReset(false), 2000);
    } catch {
      // Ignore if clipboard access is blocked
    }
  };

  const handleExport = async (type: 'excel' | 'pdf') => {
    try {
      const endpoint = `/teacher/export/${type}?semester=5${selectedSubject ? `&subject=${selectedSubject}` : ''}`;
      const res = await api.get(endpoint, { responseType: 'blob' });
      const mime = type === 'excel'
        ? 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        : 'application/pdf';
      const blob = new Blob([res.data], { type: mime });
      const downloadUrl = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = downloadUrl;
      a.download = `Remedial_Students_List_Sem_5.${type === 'excel' ? 'xlsx' : 'pdf'}`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      window.URL.revokeObjectURL(downloadUrl);
    } catch (err) {
      console.error('Failed to export remedial list', err);
    }
  };

  if (loading && !stats) {
    return (
      <div className="flex items-center justify-center h-96">
        <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-brand-600"></div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 bg-white p-6 rounded-2xl shadow-sm border border-slate-200">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Faculty Remedial Management Hub</h1>
          <p className="text-sm text-slate-500 mt-1">
            Automated student marks segregation, subject-wise analytics, and timetable publishing
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            to="/teacher/upload"
            className="inline-flex items-center space-x-1.5 px-4 py-2 bg-brand-600 hover:bg-brand-700 text-white text-sm font-semibold rounded-lg shadow-sm transition"
          >
            <Upload className="w-4 h-4" />
            <span>Upload Marksheet</span>
          </Link>
          <button
            onClick={() => handleExport('excel')}
            className="inline-flex items-center space-x-1 px-3 py-2 bg-emerald-50 hover:bg-emerald-100 text-emerald-700 text-sm font-medium rounded-lg border border-emerald-200 transition"
          >
            <FileSpreadsheet className="w-4 h-4" />
            <span>Export Excel</span>
          </button>
          <button
            onClick={() => handleExport('pdf')}
            className="inline-flex items-center space-x-1 px-3 py-2 bg-rose-50 hover:bg-rose-100 text-rose-700 text-sm font-medium rounded-lg border border-rose-200 transition"
          >
            <FileText className="w-4 h-4" />
            <span>Export PDF</span>
          </button>
        </div>
      </div>

      {/* KPI Stats Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex items-center space-x-4">
          <div className="p-3 bg-blue-50 text-blue-600 rounded-xl">
            <Users className="w-6 h-6" />
          </div>
          <div>
            <div className="text-2xl font-bold text-slate-900">{stats?.total_students || 0}</div>
            <div className="text-xs font-medium text-slate-500">Total Enrolled Students</div>
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex items-center space-x-4">
          <div className="p-3 bg-emerald-50 text-emerald-600 rounded-xl">
            <CheckCircle className="w-6 h-6" />
          </div>
          <div>
            <div className="text-2xl font-bold text-emerald-700">{stats?.eligible_students || 0}</div>
            <div className="text-xs font-medium text-slate-500">Eligible (All Passed)</div>
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex items-center space-x-4">
          <div className="p-3 bg-red-50 text-red-600 rounded-xl">
            <AlertTriangle className="w-6 h-6" />
          </div>
          <div>
            <div className="text-2xl font-bold text-red-600">{stats?.remedial_students || 0}</div>
            <div className="text-xs font-medium text-slate-500">Students Requiring Remedial</div>
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex items-center space-x-4">
          <div className="p-3 bg-indigo-50 text-indigo-600 rounded-xl">
            <BookOpen className="w-6 h-6" />
          </div>
          <div>
            <div className="text-2xl font-bold text-indigo-700">{stats?.total_subjects || 4}</div>
            <div className="text-xs font-medium text-slate-500">Curriculum Subjects</div>
          </div>
        </div>
      </div>

      {/* Analytics Charts & Subject Breakdown */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white p-6 rounded-2xl border border-slate-200 shadow-sm">
          <div className="flex justify-between items-center mb-4">
            <div>
              <h2 className="text-base font-bold text-slate-900">Student Segregation by Subject</h2>
              <p className="text-xs text-slate-500">Comparison of Eligible vs Remedial students per course</p>
            </div>
            <span className="text-xs font-medium bg-slate-100 text-slate-600 px-2.5 py-1 rounded-full">
              Criteria: Subject-Specific Thresholds
            </span>
          </div>

          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={stats?.subject_breakdown || []} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                <XAxis dataKey="subject_code" tick={{ fontSize: 12, fill: '#64748b' }} />
                <YAxis tick={{ fontSize: 12, fill: '#64748b' }} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#1e293b', color: '#fff', borderRadius: '8px', border: 'none' }}
                />
                <Legend wrapperStyle={{ fontSize: '12px', paddingTop: '10px' }} />
                <Bar dataKey="eligible_count" name="Eligible" fill="#10b981" radius={[4, 4, 0, 0]} />
                <Bar dataKey="remedial_count" name="Remedial Required" fill="#ef4444" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Subject-Wise Risk Indicator */}
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm flex flex-col justify-between">
          <div>
            <h2 className="text-base font-bold text-slate-900 mb-1">Subject Intervention Radar</h2>
            <p className="text-xs text-slate-500 mb-4">Percentage of students needing remedial classes</p>

            <div className="space-y-4">
              {stats?.subject_breakdown.map((sub) => (
                <div key={sub.subject_code} className="space-y-1.5">
                  <div className="flex justify-between text-xs font-semibold">
                    <span className="text-slate-700">{sub.subject_code} - {sub.subject_name}</span>
                    <span className={sub.remedial_count > 0 ? 'text-red-600' : 'text-emerald-600'}>
                      {sub.remedial_count} Remedial ({sub.remedial_percentage}%)
                    </span>
                  </div>
                  <div className="w-full bg-slate-100 rounded-full h-2 overflow-hidden">
                    <div
                      className={`h-2 rounded-full ${
                        sub.remedial_percentage > 40
                          ? 'bg-red-500'
                          : sub.remedial_percentage > 20
                          ? 'bg-amber-500'
                          : 'bg-emerald-500'
                      }`}
                      style={{ width: `${Math.min(100, Math.max(sub.remedial_percentage, 5))}%` }}
                    ></div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="pt-4 border-t border-slate-100 mt-4">
            <Link
              to="/teacher/remedials"
              className="text-xs font-semibold text-brand-600 hover:text-brand-800 flex items-center justify-between"
            >
              <span>View full Subject-wise Remedial Rosters</span>
              <ArrowUpRight className="w-4 h-4" />
            </Link>
          </div>
        </div>
      </div>

      {/* Assigned Remedial Schedule Snapshot */}
      {stats?.assigned_classes && stats.assigned_classes.length > 0 && (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-5">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-3">
            <div>
              <h2 className="text-base font-bold text-slate-900">Assigned Remedial Classes</h2>
              <p className="text-xs text-slate-500">Schedules assigned to you or updated by university administration</p>
            </div>
            <Link
              to="/teacher/timetable"
              className="text-xs font-semibold text-brand-600 hover:text-brand-800 inline-flex items-center space-x-1"
            >
              <span>Open Timetable Manager</span>
              <ArrowUpRight className="w-4 h-4" />
            </Link>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {stats.assigned_classes.map((cls) => (
              <div key={cls.id} className="p-3.5 bg-slate-50 rounded-xl border border-slate-200 text-xs space-y-1">
                <div className="flex justify-between items-center">
                  <span className="font-mono font-bold text-brand-700">{cls.subject_code}</span>
                  <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${cls.is_published ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'}`}>
                    {cls.is_published ? 'Published' : 'Draft'}
                  </span>
                </div>
                <div className="font-semibold text-slate-800">{cls.subject_name}</div>
                <div className="text-slate-600">
                  {cls.session_date} ({cls.session_day || '-'}) &bull; {cls.start_time} - {cls.end_time}
                </div>
                <div className="text-slate-500">
                  Room: <b>{cls.room_number || cls.classroom || 'Not Assigned'}</b> &bull; Enrolled: <b>{cls.enrolled_student_count}</b>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Student Records List with Real-time Search and Filter */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="p-5 border-b border-slate-200 flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
          <div>
            <h2 className="text-base font-bold text-slate-900">Student Performance Directory</h2>
            <p className="text-xs text-slate-500">Live search by USN or name, filter by subject eligibility</p>
          </div>

          <div className="flex flex-wrap items-center gap-2 w-full sm:w-auto">
            {/* Search Input */}
            <div className="relative flex-1 sm:w-64">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="text"
                placeholder="Search USN or Name..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="w-full pl-9 pr-3 py-1.5 text-xs border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
              />
            </div>

            {/* Subject Filter */}
            <select
              value={selectedSubject}
              onChange={(e) => setSelectedSubject(e.target.value)}
              className="text-xs border border-slate-300 rounded-lg px-2.5 py-1.5 focus:outline-none focus:ring-2 focus:ring-brand-500 text-slate-700"
            >
              <option value="">All Subjects</option>
              {(stats?.subject_breakdown && stats.subject_breakdown.length > 0
                ? stats.subject_breakdown.map((sub) => (
                    <option key={sub.subject_code} value={sub.subject_code}>
                      {sub.subject_code}
                    </option>
                  ))
                : ['DBMS', 'CN', 'ADA', 'AI'].map((code) => (
                    <option key={code} value={code}>
                      {code}
                    </option>
                  )))}
            </select>

            {/* Status Filter */}
            <select
              value={selectedStatus}
              onChange={(e) => setSelectedStatus(e.target.value)}
              className="text-xs border border-slate-300 rounded-lg px-2.5 py-1.5 focus:outline-none focus:ring-2 focus:ring-brand-500 text-slate-700"
            >
              <option value="">All Statuses</option>
              <option value="ELIGIBLE">Eligible</option>
              <option value="REMEDIAL REQUIRED">Remedial Required</option>
            </select>
          </div>
        </div>

        <div className="overflow-x-auto">
          {actionError && (
            <div className="m-4 bg-red-50 border border-red-200 text-red-700 px-3.5 py-2 rounded-lg text-xs">
              {actionError}
            </div>
          )}
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider font-semibold border-b border-slate-200">
              <tr>
                <th className="px-5 py-3">USN</th>
                <th className="px-5 py-3">Student Name</th>
                <th className="px-5 py-3">Department</th>
                <th className="px-5 py-3">Subject Marks Breakdown</th>
                <th className="px-5 py-3 text-center">Intervention Status</th>
                <th className="px-5 py-3 text-right">Account Access</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {students.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-8 text-center text-slate-400">
                    No student records matching current search and filter criteria.
                  </td>
                </tr>
              ) : (
                students.map((student) => {
                  const failedSubjectsCount = student.marks.filter((m) => isSubjectRemedial(m.status)).length;
                  const isEligible = student.is_eligible && failedSubjectsCount === 0;

                  return (
                    <tr key={student.id} className="hover:bg-slate-50/80 transition-colors">
                      <td className="px-5 py-3.5 font-mono font-bold text-slate-900 whitespace-nowrap">
                        <div>{student.usn}</div>
                        {student.must_change_password && (
                          <span className="inline-block mt-0.5 text-[10px] font-sans font-semibold bg-amber-50 text-amber-700 border border-amber-200 px-1.5 py-0.5 rounded">
                            Temp Password Pending
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-3.5 font-semibold text-slate-800 whitespace-nowrap">{student.name}</td>
                      <td className="px-5 py-3.5 text-slate-500 whitespace-nowrap">{student.department} (Sem {student.semester})</td>
                      <td className="px-5 py-3.5">
                        <div className="flex flex-wrap gap-1.5">
                          {student.marks.map((m) => {
                            const isRem = isSubjectRemedial(m.status);
                            return (
                              <span
                                key={m.subject_code}
                                className={`inline-flex items-center space-x-1 px-2.5 py-1 rounded text-xs font-medium border ${
                                  isRem
                                    ? 'bg-red-50 text-red-700 border-red-200 shadow-xs'
                                    : 'bg-emerald-50 text-emerald-700 border-emerald-200 shadow-xs'
                                }`}
                              >
                                <span className="font-semibold">{m.subject_code}:</span>
                                <b>{m.marks_obtained}/{m.max_marks}</b>
                              </span>
                            );
                          })}
                        </div>
                      </td>
                      <td className="px-5 py-3.5 text-center whitespace-nowrap">
                        {isEligible ? (
                          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-800 border border-emerald-200 shadow-sm">
                            <CheckCircle className="w-3.5 h-3.5 text-emerald-600 shrink-0" aria-hidden="true" />
                            <span>ELIGIBLE</span>
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-red-100 text-red-800 border border-red-200 shadow-sm">
                            <AlertTriangle className="w-3.5 h-3.5 text-red-600 shrink-0" aria-hidden="true" />
                            <span>REMEDIAL ({failedSubjectsCount})</span>
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-3.5 text-right whitespace-nowrap">
                        <button
                          type="button"
                          disabled={resettingId === student.id}
                          onClick={() => handleResetStudentPassword(student)}
                          className="inline-flex items-center space-x-1 px-2.5 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg border border-slate-200 text-xs font-semibold transition disabled:opacity-50"
                        >
                          <KeyRound className="w-3.5 h-3.5 text-slate-600" />
                          <span>{resettingId === student.id ? 'Resetting...' : 'Reset Password'}</span>
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {resetModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl max-w-md w-full overflow-hidden">
            <div className="p-5 border-b border-slate-200 flex items-center justify-between bg-amber-50/70">
              <div className="flex items-center space-x-2.5">
                <KeyRound className="w-5 h-5 text-amber-700" />
                <h3 className="text-base font-bold text-slate-900">Temporary Student Credentials</h3>
              </div>
              <button
                type="button"
                onClick={() => setResetModal(null)}
                className="text-slate-400 hover:text-slate-700"
                aria-label="Close modal"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-5 space-y-4 text-xs">
              <p className="text-slate-600">{resetModal.message}</p>
              <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-2">
                <div className="flex justify-between">
                  <span className="text-slate-500 font-medium">Student:</span>
                  <span className="font-semibold text-slate-900">{resetModal.name}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500 font-medium">USN (Username):</span>
                  <span className="font-mono font-bold text-slate-900">{resetModal.username}</span>
                </div>
                <div className="flex justify-between items-center pt-1 border-t border-slate-200">
                  <span className="text-slate-500 font-medium">Temporary Password:</span>
                  <span className="font-mono font-bold text-sm text-brand-700 bg-white px-2.5 py-1 rounded border border-slate-300">
                    {resetModal.temporary_password}
                  </span>
                </div>
              </div>
              <div className="flex justify-end space-x-2">
                <button
                  type="button"
                  onClick={handleCopyResetCredential}
                  className="inline-flex items-center space-x-1.5 px-3.5 py-2 bg-slate-100 hover:bg-slate-200 text-slate-800 font-semibold rounded-lg transition"
                >
                  <Copy className="w-3.5 h-3.5" />
                  <span>{copiedReset ? 'Copied' : 'Copy Credentials'}</span>
                </button>
                <button
                  type="button"
                  onClick={() => setResetModal(null)}
                  className="px-4 py-2 bg-brand-600 hover:bg-brand-700 text-white font-semibold rounded-lg transition"
                >
                  Done
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
