import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../api/client';
import {
  Users,
  BookOpen,
  FileSpreadsheet,
  Calendar,
  AlertTriangle,
  ArrowRight,
  Search,
  Shield,
} from 'lucide-react';

interface AdminTeacherSummary {
  id: number;
  user_id: number;
  name: string;
  employee_id?: string | null;
  email?: string | null;
  department: string;
  approval_status: string;
  is_admin: boolean;
  subjects_count: number;
  total_students: number;
  remedial_students: number;
  uploaded_marksheets_count: number;
  timetables_count: number;
  assigned_subjects: string[];
}

export const AdminTeacherMonitoring: React.FC = () => {
  const [teachers, setTeachers] = useState<AdminTeacherSummary[]>([]);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const loadTeachers = async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await api.get('/admin/teachers?semester=5');
        setTeachers(res.data);
      } catch (err: any) {
        setError(err.response?.data?.detail || 'Failed to load approved teachers.');
      } finally {
        setLoading(false);
      }
    };
    loadTeachers();
  }, []);

  const filtered = teachers.filter((t) => {
    if (!search.trim()) return true;
    const q = search.trim().toLowerCase();
    return (
      t.name.toLowerCase().includes(q) ||
      (t.employee_id || '').toLowerCase().includes(q) ||
      (t.email || '').toLowerCase().includes(q) ||
      t.department.toLowerCase().includes(q) ||
      t.assigned_subjects.some((s) => s.toLowerCase().includes(q))
    );
  });

  return (
    <div className="space-y-6">
      <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200 flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div>
          <div className="inline-flex items-center space-x-1.5 text-xs font-semibold text-purple-700 bg-purple-50 border border-purple-200 px-2.5 py-0.5 rounded-full mb-2">
            <Shield className="w-3.5 h-3.5" />
            <span>University Faculty Overview</span>
          </div>
          <h1 className="text-2xl font-bold text-slate-900">Teacher Monitoring Directory</h1>
          <p className="text-sm text-slate-500 mt-1">
            Inspect approved faculty members, their assigned subjects, marksheets, remedial lists, and schedules.
          </p>
        </div>

        <div className="relative w-full sm:w-72">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search faculty, ID, subject..."
            className="w-full pl-9 pr-3 py-2 text-xs border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
          />
        </div>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-xl text-xs">
          {error}
        </div>
      )}

      {loading ? (
        <div className="flex items-center justify-center h-64">
          <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-brand-600"></div>
        </div>
      ) : filtered.length === 0 ? (
        <div className="bg-white p-10 rounded-2xl border border-slate-200 text-center text-sm text-slate-500">
          No approved teachers match your search criteria.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {filtered.map((t) => (
            <div
              key={t.id}
              className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm hover:border-brand-400 transition space-y-4"
            >
              <div className="flex justify-between items-start gap-3">
                <div>
                  <div className="flex items-center space-x-2">
                    <h2 className="text-lg font-bold text-slate-900">{t.name}</h2>
                    {t.is_admin && (
                      <span className="text-[10px] font-bold bg-purple-100 text-purple-800 px-2 py-0.5 rounded-full">
                        ADMIN
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5">
                    {t.department} &bull; ID: <span className="font-mono font-semibold">{t.employee_id || '-'}</span>
                  </p>
                  {t.email && <p className="text-xs text-slate-400 mt-0.5">{t.email}</p>}
                </div>
                <span className="px-2.5 py-1 rounded-full text-[11px] font-semibold bg-emerald-100 text-emerald-800">
                  APPROVED
                </span>
              </div>

              <div className="grid grid-cols-4 gap-2 text-center text-xs">
                <div className="bg-slate-50 rounded-xl p-2.5 border border-slate-100">
                  <div className="font-bold text-base text-slate-900">{t.subjects_count}</div>
                  <div className="text-[10px] text-slate-500 flex items-center justify-center gap-1">
                    <BookOpen className="w-3 h-3" />
                    <span>Subjects</span>
                  </div>
                </div>
                <div className="bg-slate-50 rounded-xl p-2.5 border border-slate-100">
                  <div className="font-bold text-base text-slate-900">{t.total_students}</div>
                  <div className="text-[10px] text-slate-500 flex items-center justify-center gap-1">
                    <Users className="w-3 h-3" />
                    <span>Students</span>
                  </div>
                </div>
                <div className="bg-rose-50/70 rounded-xl p-2.5 border border-rose-100">
                  <div className="font-bold text-base text-rose-700">{t.remedial_students}</div>
                  <div className="text-[10px] text-rose-600 flex items-center justify-center gap-1">
                    <AlertTriangle className="w-3 h-3" />
                    <span>Remedial</span>
                  </div>
                </div>
                <div className="bg-blue-50/70 rounded-xl p-2.5 border border-blue-100">
                  <div className="font-bold text-base text-blue-700">{t.timetables_count}</div>
                  <div className="text-[10px] text-blue-600 flex items-center justify-center gap-1">
                    <Calendar className="w-3 h-3" />
                    <span>Classes</span>
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap gap-1.5 min-h-[24px]">
                {t.assigned_subjects.length > 0 ? (
                  t.assigned_subjects.map((code) => (
                    <span
                      key={code}
                      className="text-[11px] font-mono font-semibold bg-slate-100 text-slate-700 border border-slate-200 px-2 py-0.5 rounded"
                    >
                      {code}
                    </span>
                  ))
                ) : (
                  <span className="text-xs text-slate-400 italic">No subjects assigned or uploaded yet</span>
                )}
              </div>

              <div className="pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
                <span className="text-slate-500 inline-flex items-center space-x-1">
                  <FileSpreadsheet className="w-3.5 h-3.5 text-slate-400" />
                  <span>{t.uploaded_marksheets_count} marksheet upload(s)</span>
                </span>
                <Link
                  to={`/admin/teachers/${t.id}`}
                  className="inline-flex items-center space-x-1.5 px-3.5 py-2 bg-brand-600 hover:bg-brand-700 text-white font-semibold rounded-lg shadow-sm transition"
                >
                  <span>View Dashboard</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
