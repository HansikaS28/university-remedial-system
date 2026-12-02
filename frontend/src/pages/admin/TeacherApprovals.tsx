import React, { useEffect, useState } from 'react';
import { api } from '../../api/client';
import {
  UserCheck,
  Clock,
  CheckCircle2,
  XCircle,
  RefreshCw,
  AlertCircle,
  Shield,
} from 'lucide-react';

interface TeacherRegistrationItem {
  id: number;
  user_id: number;
  name: string;
  employee_id: string | null;
  email: string | null;
  department: string;
  approval_status: 'PENDING' | 'APPROVED' | 'REJECTED';
  is_active: boolean;
  is_admin: boolean;
  created_at?: string | null;
  reviewed_at?: string | null;
}

export const TeacherApprovals: React.FC = () => {
  const [registrations, setRegistrations] = useState<TeacherRegistrationItem[]>([]);
  const [statusFilter, setStatusFilter] = useState<'ALL' | 'PENDING' | 'APPROVED' | 'REJECTED'>('ALL');
  const [loading, setLoading] = useState(true);
  const [actionId, setActionId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const fetchRegistrations = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.get('/admin/teacher-registrations');
      setRegistrations(res.data);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to load teacher registrations.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchRegistrations();
  }, []);

  const handleDecision = async (teacherId: number, action: 'approve' | 'reject') => {
    setActionId(teacherId);
    setError(null);
    setFeedback(null);
    try {
      const res = await api.post(`/admin/teacher-registrations/${teacherId}/${action}`);
      const updated: TeacherRegistrationItem = res.data;
      setRegistrations((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
      setFeedback(
        action === 'approve'
          ? `Approved ${updated.name} (${updated.employee_id || updated.email}).`
          : `Rejected registration for ${updated.name}.`
      );
    } catch (err: any) {
      setError(err.response?.data?.detail || `Failed to ${action} registration.`);
    } finally {
      setActionId(null);
    }
  };

  const pendingCount = registrations.filter((r) => r.approval_status === 'PENDING').length;
  const approvedCount = registrations.filter((r) => r.approval_status === 'APPROVED').length;
  const rejectedCount = registrations.filter((r) => r.approval_status === 'REJECTED').length;

  const filtered =
    statusFilter === 'ALL'
      ? registrations
      : registrations.filter((r) => r.approval_status === statusFilter);

  return (
    <div className="space-y-6">
      <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200 flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div>
          <div className="inline-flex items-center space-x-1.5 text-xs font-semibold text-purple-700 bg-purple-50 border border-purple-200 px-2.5 py-0.5 rounded-full mb-2">
            <Shield className="w-3.5 h-3.5" />
            <span>Administrator Portal</span>
          </div>
          <h1 className="text-2xl font-bold text-slate-900">Faculty Registration Approvals</h1>
          <p className="text-sm text-slate-500 mt-1">
            Review and approve pending Teacher sign-up requests before granting Faculty Dashboard access.
          </p>
        </div>

        <button
          type="button"
          onClick={fetchRegistrations}
          disabled={loading}
          className="inline-flex items-center space-x-1.5 px-3.5 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold rounded-lg transition"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          <span>Refresh</span>
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex items-center space-x-3">
          <div className="p-3 bg-amber-50 text-amber-600 rounded-xl">
            <Clock className="w-6 h-6" />
          </div>
          <div>
            <div className="text-2xl font-bold text-amber-700">{pendingCount}</div>
            <div className="text-xs font-medium text-slate-500">Pending Review</div>
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex items-center space-x-3">
          <div className="p-3 bg-emerald-50 text-emerald-600 rounded-xl">
            <CheckCircle2 className="w-6 h-6" />
          </div>
          <div>
            <div className="text-2xl font-bold text-emerald-700">{approvedCount}</div>
            <div className="text-xs font-medium text-slate-500">Approved Faculty</div>
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex items-center space-x-3">
          <div className="p-3 bg-rose-50 text-rose-600 rounded-xl">
            <XCircle className="w-6 h-6" />
          </div>
          <div>
            <div className="text-2xl font-bold text-rose-700">{rejectedCount}</div>
            <div className="text-xs font-medium text-slate-500">Rejected Requests</div>
          </div>
        </div>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-xl text-xs flex items-center space-x-2">
          <AlertCircle className="w-4 h-4 text-red-600 flex-shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {feedback && (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 px-4 py-3 rounded-xl text-xs flex items-center space-x-2">
          <CheckCircle2 className="w-4 h-4 text-emerald-600 flex-shrink-0" />
          <span>{feedback}</span>
        </div>
      )}

      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="p-5 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center space-x-2">
            <UserCheck className="w-5 h-5 text-brand-600" />
            <h2 className="text-base font-bold text-slate-900">Teacher Directory & Pending Queue</h2>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {(['ALL', 'PENDING', 'APPROVED', 'REJECTED'] as const).map((tab) => (
              <button
                key={tab}
                type="button"
                onClick={() => setStatusFilter(tab)}
                className={`px-3 py-1.5 text-xs font-semibold rounded-lg border transition ${
                  statusFilter === tab
                    ? 'bg-brand-600 text-white border-brand-600'
                    : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                }`}
              >
                {tab}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-600 uppercase font-semibold border-b border-slate-200">
              <tr>
                <th className="px-5 py-3">Faculty Name</th>
                <th className="px-5 py-3">Employee ID</th>
                <th className="px-5 py-3">Email</th>
                <th className="px-5 py-3">Department</th>
                <th className="px-5 py-3 text-center">Approval Status</th>
                <th className="px-5 py-3 text-right">Admin Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={6} className="px-5 py-10 text-center text-slate-400">
                    Loading teacher registrations...
                  </td>
                </tr>
              ) : filtered.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-10 text-center text-slate-400">
                    No teacher registrations matching the selected filter.
                  </td>
                </tr>
              ) : (
                filtered.map((t) => (
                  <tr key={t.id} className="hover:bg-slate-50/70 transition">
                    <td className="px-5 py-3.5 font-semibold text-slate-900">
                      <div className="flex items-center space-x-2">
                        <span>{t.name}</span>
                        {t.is_admin && (
                          <span className="text-[10px] font-bold bg-purple-100 text-purple-800 px-2 py-0.5 rounded-full">
                            ADMIN
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-5 py-3.5 font-mono font-bold text-slate-700">{t.employee_id || '-'}</td>
                    <td className="px-5 py-3.5 text-slate-600">{t.email || '-'}</td>
                    <td className="px-5 py-3.5 text-slate-600">{t.department}</td>
                    <td className="px-5 py-3.5 text-center">
                      {t.approval_status === 'APPROVED' ? (
                        <span className="inline-flex items-center space-x-1 px-2.5 py-1 rounded-full bg-emerald-100 text-emerald-800 font-semibold">
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          <span>APPROVED</span>
                        </span>
                      ) : t.approval_status === 'REJECTED' ? (
                        <span className="inline-flex items-center space-x-1 px-2.5 py-1 rounded-full bg-rose-100 text-rose-800 font-semibold">
                          <XCircle className="w-3.5 h-3.5" />
                          <span>REJECTED</span>
                        </span>
                      ) : (
                        <span className="inline-flex items-center space-x-1 px-2.5 py-1 rounded-full bg-amber-100 text-amber-800 font-semibold">
                          <Clock className="w-3.5 h-3.5" />
                          <span>PENDING</span>
                        </span>
                      )}
                    </td>
                    <td className="px-5 py-3.5 text-right space-x-2 whitespace-nowrap">
                      {!t.is_admin && (
                        <>
                          {t.approval_status !== 'APPROVED' && (
                            <button
                              type="button"
                              disabled={actionId === t.id}
                              onClick={() => handleDecision(t.id, 'approve')}
                              className="px-3 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white font-semibold rounded-lg transition disabled:opacity-50"
                            >
                              Approve
                            </button>
                          )}
                          {t.approval_status !== 'REJECTED' && (
                            <button
                              type="button"
                              disabled={actionId === t.id}
                              onClick={() => handleDecision(t.id, 'reject')}
                              className="px-3 py-1.5 bg-rose-600 hover:bg-rose-700 text-white font-semibold rounded-lg transition disabled:opacity-50"
                            >
                              Reject
                            </button>
                          )}
                        </>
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
