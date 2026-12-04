import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api } from '../../api/client';
import {
  ArrowLeft,
  Users,
  CheckCircle,
  AlertTriangle,
  BookOpen,
  Calendar,
  Clock,
  MapPin,
  FileSpreadsheet,
  Shield,
} from 'lucide-react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts';

interface TeacherDashboardPayload {
  teacher: {
    id: number;
    name: string;
    employee_id?: string | null;
    email?: string | null;
    department: string;
    approval_status: string;
    is_admin: boolean;
  };
  assigned_subjects: Array<{
    id: number;
    code: string;
    name: string;
    semester: number;
    min_marks: number;
    max_marks: number;
  }>;
  stats: {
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
  };
  students: Array<{
    id: number;
    usn: string;
    name: string;
    department: string;
    semester: number;
    marks: Array<{
      subject_code: string;
      marks_obtained: number;
      max_marks: number;
      status: string;
    }>;
    remedial_count: number;
    is_eligible: boolean;
  }>;
  remedial_lists: Array<{
    subject_code: string;
    subject_name: string;
    min_criteria: number;
    max_marks: number;
    total_remedial_students: number;
    students: Array<{
      student_id: number;
      usn: string;
      name: string;
      marks_obtained: number;
      max_marks: number;
      min_criteria: number;
      deficit: number;
    }>;
  }>;
  uploaded_marksheets: Array<{
    id: number;
    filename: string;
    file_type: string;
    upload_date: string;
    total_records: number;
    status: string;
  }>;
  timetables: Array<{
    id: number;
    subject_code: string;
    subject_name: string;
    faculty_name: string;
    session_date: string;
    session_day?: string;
    start_time: string;
    end_time: string;
    classroom: string;
    room_number?: string | null;
    is_published: boolean;
    enrolled_student_count: number;
  }>;
}

export const AdminTeacherDetail: React.FC = () => {
  const { teacherId } = useParams<{ teacherId: string }>();
  const [data, setData] = useState<TeacherDashboardPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchTeacherDashboard = async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await api.get(`/admin/teachers/${teacherId}/dashboard?semester=5`);
        setData(res.data);
      } catch (err: any) {
        setError(err.response?.data?.detail || 'Failed to load teacher monitoring dashboard.');
      } finally {
        setLoading(false);
      }
    };
    if (teacherId) {
      fetchTeacherDashboard();
    }
  }, [teacherId]);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96">
        <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-brand-600"></div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="space-y-4">
        <Link to="/admin/teachers" className="inline-flex items-center space-x-1 text-xs font-semibold text-brand-600">
          <ArrowLeft className="w-4 h-4" />
          <span>Back to Teacher Directory</span>
        </Link>
        <div className="bg-red-50 border border-red-200 text-red-700 p-6 rounded-2xl text-sm">
          {error || 'Teacher record not found.'}
        </div>
      </div>
    );
  }

  const { teacher, assigned_subjects, stats, students, remedial_lists, uploaded_marksheets, timetables } = data;

  return (
    <div className="space-y-6">
      <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200 flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div>
          <Link
            to="/admin/teachers"
            className="inline-flex items-center space-x-1 text-xs font-semibold text-brand-600 hover:text-brand-800 mb-2"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Back to All Teachers</span>
          </Link>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold text-slate-900">{teacher.name}</h1>
            <span className="inline-flex items-center space-x-1 text-[11px] font-semibold bg-purple-100 text-purple-800 px-2.5 py-0.5 rounded-full">
              <Shield className="w-3 h-3" />
              <span>Admin Read-Only Monitoring</span>
            </span>
          </div>
          <p className="text-xs text-slate-500 mt-1">
            {teacher.department} &bull; Employee ID: <span className="font-mono font-bold">{teacher.employee_id || '-'}</span> &bull; Email: {teacher.email || '-'}
          </p>
        </div>

        <Link
          to="/admin/timetable"
          className="inline-flex items-center space-x-1.5 px-4 py-2 bg-brand-600 hover:bg-brand-700 text-white text-xs font-semibold rounded-lg shadow-sm transition"
        >
          <Calendar className="w-4 h-4" />
          <span>Manage University Timetable</span>
        </Link>
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex items-center space-x-4">
          <div className="p-3 bg-blue-50 text-blue-600 rounded-xl"><Users className="w-6 h-6" /></div>
          <div>
            <div className="text-2xl font-bold text-slate-900">{stats.total_students}</div>
            <div className="text-xs font-medium text-slate-500">Active Batch Students</div>
          </div>
        </div>
        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex items-center space-x-4">
          <div className="p-3 bg-emerald-50 text-emerald-600 rounded-xl"><CheckCircle className="w-6 h-6" /></div>
          <div>
            <div className="text-2xl font-bold text-emerald-700">{stats.eligible_students}</div>
            <div className="text-xs font-medium text-slate-500">Eligible Students</div>
          </div>
        </div>
        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex items-center space-x-4">
          <div className="p-3 bg-red-50 text-red-600 rounded-xl"><AlertTriangle className="w-6 h-6" /></div>
          <div>
            <div className="text-2xl font-bold text-red-600">{stats.remedial_students}</div>
            <div className="text-xs font-medium text-slate-500">Requiring Remedial</div>
          </div>
        </div>
        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex items-center space-x-4">
          <div className="p-3 bg-indigo-50 text-indigo-600 rounded-xl"><BookOpen className="w-6 h-6" /></div>
          <div>
            <div className="text-2xl font-bold text-indigo-700">{assigned_subjects.length}</div>
            <div className="text-xs font-medium text-slate-500">Assigned Subjects</div>
          </div>
        </div>
      </div>

      {/* Performance Analysis Chart + Assigned Subjects */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white p-6 rounded-2xl border border-slate-200 shadow-sm">
          <h2 className="text-base font-bold text-slate-900 mb-1">Performance Analysis by Subject</h2>
          <p className="text-xs text-slate-500 mb-4">Eligible vs remedial students in {teacher.name}'s latest batch</p>
          {stats.subject_breakdown.length > 0 ? (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={stats.subject_breakdown} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                  <XAxis dataKey="subject_code" tick={{ fontSize: 12, fill: '#64748b' }} />
                  <YAxis tick={{ fontSize: 12, fill: '#64748b' }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: '12px' }} />
                  <Bar dataKey="eligible_count" name="Eligible" fill="#10b981" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="remedial_count" name="Remedial Required" fill="#ef4444" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-40 flex items-center justify-center text-xs text-slate-400">
              No marksheet performance data uploaded by this faculty member yet.
            </div>
          )}
        </div>

        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm space-y-3">
          <h2 className="text-base font-bold text-slate-900">Assigned Subjects & Thresholds</h2>
          {assigned_subjects.length === 0 ? (
            <p className="text-xs text-slate-400">No subjects assigned yet.</p>
          ) : (
            <div className="space-y-2.5">
              {assigned_subjects.map((sub) => (
                <div key={sub.id} className="p-3 bg-slate-50 rounded-xl border border-slate-200 text-xs">
                  <div className="flex justify-between items-center font-bold text-slate-900">
                    <span className="font-mono text-brand-700">{sub.code}</span>
                    <span>Pass: {sub.min_marks} / {sub.max_marks}</span>
                  </div>
                  <div className="text-slate-500 mt-0.5">{sub.name}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Timetables & Uploaded Marksheets */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="p-5 border-b border-slate-200 flex items-center justify-between">
            <div className="flex items-center space-x-2">
              <Calendar className="w-4 h-4 text-brand-600" />
              <h2 className="text-base font-bold text-slate-900">Assigned Remedial Timetables ({timetables.length})</h2>
            </div>
          </div>
          <div className="p-5 space-y-3">
            {timetables.length === 0 ? (
              <p className="text-xs text-slate-400 text-center py-4">No remedial classes scheduled for this faculty member.</p>
            ) : (
              timetables.map((c) => (
                <div key={c.id} className="p-3.5 bg-slate-50 rounded-xl border border-slate-200 text-xs space-y-1.5">
                  <div className="flex justify-between items-center">
                    <span className="font-bold text-slate-900">{c.subject_code} - {c.subject_name}</span>
                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${c.is_published ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'}`}>
                      {c.is_published ? 'Published' : 'Draft'}
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-3 text-slate-600">
                    <span className="inline-flex items-center space-x-1">
                      <Calendar className="w-3.5 h-3.5 text-slate-400" />
                      <span>{c.session_date} ({c.session_day || '-'})</span>
                    </span>
                    <span className="inline-flex items-center space-x-1">
                      <Clock className="w-3.5 h-3.5 text-slate-400" />
                      <span>{c.start_time} - {c.end_time}</span>
                    </span>
                    <span className="inline-flex items-center space-x-1">
                      <MapPin className="w-3.5 h-3.5 text-slate-400" />
                      <span>Room: {c.room_number || c.classroom || 'Not Assigned'}</span>
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-500">Enrolled remedial students: <b>{c.enrolled_student_count}</b></div>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="p-5 border-b border-slate-200 flex items-center space-x-2">
            <FileSpreadsheet className="w-4 h-4 text-emerald-600" />
            <h2 className="text-base font-bold text-slate-900">Uploaded Marksheets ({uploaded_marksheets.length})</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-600 uppercase font-semibold border-b border-slate-200">
                <tr>
                  <th className="px-4 py-2.5">File</th>
                  <th className="px-4 py-2.5">Date</th>
                  <th className="px-4 py-2.5 text-center">Records</th>
                  <th className="px-4 py-2.5 text-center">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {uploaded_marksheets.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="px-4 py-8 text-center text-slate-400">
                      No marksheet uploads recorded.
                    </td>
                  </tr>
                ) : (
                  uploaded_marksheets.map((u) => (
                    <tr key={u.id}>
                      <td className="px-4 py-2.5 font-medium text-slate-800">{u.filename}</td>
                      <td className="px-4 py-2.5 text-slate-500">{u.upload_date}</td>
                      <td className="px-4 py-2.5 text-center font-mono">{u.total_records}</td>
                      <td className="px-4 py-2.5 text-center">
                        <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 font-semibold text-[10px]">
                          {u.status}
                        </span>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Subject-Wise Remedial Lists */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="p-5 border-b border-slate-200">
          <h2 className="text-base font-bold text-slate-900">Remedial Student Lists</h2>
          <p className="text-xs text-slate-500">Students below minimum threshold in {teacher.name}'s active upload batch</p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-600 uppercase font-semibold border-b border-slate-200">
              <tr>
                <th className="px-5 py-3">Subject</th>
                <th className="px-5 py-3">USN</th>
                <th className="px-5 py-3">Student Name</th>
                <th className="px-5 py-3 text-center">Marks</th>
                <th className="px-5 py-3 text-center">Pass Criteria</th>
                <th className="px-5 py-3 text-center">Deficit</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {remedial_lists.flatMap((l) =>
                l.students.map((st) => (
                  <tr key={`${l.subject_code}-${st.student_id}`}>
                    <td className="px-5 py-3 font-bold text-slate-800">{l.subject_code}</td>
                    <td className="px-5 py-3 font-mono font-bold text-slate-900">{st.usn}</td>
                    <td className="px-5 py-3 text-slate-700">{st.name}</td>
                    <td className="px-5 py-3 text-center font-mono font-bold text-red-600">
                      {st.marks_obtained} / {st.max_marks}
                    </td>
                    <td className="px-5 py-3 text-center font-mono text-slate-600">{st.min_criteria}</td>
                    <td className="px-5 py-3 text-center font-mono font-bold text-rose-700">-{st.deficit}</td>
                  </tr>
                ))
              )}
              {remedial_lists.every((l) => l.students.length === 0) && (
                <tr>
                  <td colSpan={6} className="px-5 py-8 text-center text-slate-400">
                    No remedial students in this teacher's active batch.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Students Directory */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="p-5 border-b border-slate-200">
          <h2 className="text-base font-bold text-slate-900">Students & Marks Directory ({students.length})</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-600 uppercase font-semibold border-b border-slate-200">
              <tr>
                <th className="px-5 py-3">USN</th>
                <th className="px-5 py-3">Name</th>
                <th className="px-5 py-3">Subjects Breakdown</th>
                <th className="px-5 py-3 text-center">Overall Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {students.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-5 py-8 text-center text-slate-400">
                    No evaluated students found for this faculty member.
                  </td>
                </tr>
              ) : (
                students.map((s) => (
                  <tr key={s.id}>
                    <td className="px-5 py-3 font-mono font-bold text-slate-900">{s.usn}</td>
                    <td className="px-5 py-3 font-semibold text-slate-800">{s.name}</td>
                    <td className="px-5 py-3">
                      <div className="flex flex-wrap gap-1.5">
                        {s.marks.map((m) => (
                          <span
                            key={m.subject_code}
                            className={`px-2 py-0.5 rounded border text-xs ${
                              m.status === 'REMEDIAL REQUIRED'
                                ? 'bg-red-50 text-red-700 border-red-200'
                                : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                            }`}
                          >
                            {m.subject_code}: <b>{m.marks_obtained}/{m.max_marks}</b>
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="px-5 py-3 text-center">
                      <span
                        className={`px-2.5 py-1 rounded-full font-semibold ${
                          s.is_eligible ? 'bg-emerald-100 text-emerald-800' : 'bg-red-100 text-red-800'
                        }`}
                      >
                        {s.is_eligible ? 'ELIGIBLE' : `REMEDIAL (${s.remedial_count})`}
                      </span>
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
