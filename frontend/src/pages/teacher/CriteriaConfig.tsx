import React, { useState, useEffect } from 'react';
import { api } from '../../api/client';
import { Sliders, Save, CheckCircle2, AlertCircle, RefreshCw, BookOpen } from 'lucide-react';

interface CriteriaItem {
  id: number;
  subject_id: number;
  subject_code: string;
  subject_name: string;
  semester: number;
  min_marks: number | '';
  max_marks: number | '';
}

export const CriteriaConfig: React.FC = () => {
  const [criteria, setCriteria] = useState<CriteriaItem[]>([]);
  const [semester, setSemester] = useState<number>(5);
  const [loading, setLoading] = useState<boolean>(true);
  const [saving, setSaving] = useState<boolean>(false);
  const [msg, setMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const fetchCriteria = async () => {
    setLoading(true);
    try {
      const res = await api.get(`/teacher/criteria?semester=${semester}`);
      setCriteria(res.data);
    } catch (err: any) {
      setMsg({ type: 'error', text: 'Failed to load eligibility criteria.' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchCriteria();
  }, [semester]);

  const handleChange = (index: number, field: 'min_marks' | 'max_marks', value: string) => {
    const updated = [...criteria];
    if (value === '') {
      updated[index] = { ...updated[index], [field]: '' };
      setCriteria(updated);
      return;
    }
    const num = parseFloat(value);
    if (!Number.isNaN(num)) {
      updated[index] = { ...updated[index], [field]: num };
      setCriteria(updated);
    }
  };

  const handleSave = async () => {
    setMsg(null);
    for (const c of criteria) {
      if (c.max_marks === '' || Number(c.max_marks) <= 0) {
        setMsg({ type: 'error', text: `Maximum marks for ${c.subject_code} must be greater than 0.` });
        return;
      }
      const maxNum = Number(c.max_marks);
      if (c.min_marks === '' || Number(c.min_marks) < 0 || Number(c.min_marks) > maxNum) {
        setMsg({
          type: 'error',
          text: `Passing marks for ${c.subject_code} must be between 0 and ${maxNum}.`,
        });
        return;
      }
    }

    setSaving(true);
    try {
      const payload = criteria.map((c) => ({
        subject_id: c.subject_id,
        semester: c.semester,
        min_marks: Number(c.min_marks),
        max_marks: Number(c.max_marks),
      }));

      await api.put('/teacher/criteria', payload);
      setMsg({
        type: 'success',
        text: 'Eligibility criteria updated successfully! All student marks have been dynamically re-evaluated.',
      });
    } catch (err: any) {
      setMsg({ type: 'error', text: err.response?.data?.detail || 'Failed to update criteria.' });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200 flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Subject Eligibility Criteria</h1>
          <p className="text-sm text-slate-500 mt-1">
            Configure passing thresholds for individual courses. Modifying thresholds automatically updates student segregation.
          </p>
        </div>

        <div className="flex items-center space-x-3">
          <label className="text-xs font-bold text-slate-600">Semester:</label>
          <select
            value={semester}
            onChange={(e) => setSemester(Number(e.target.value))}
            className="border border-slate-300 rounded-lg px-3 py-1.5 text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-brand-500"
          >
            {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => (
              <option key={s} value={s}>Semester {s}</option>
            ))}
          </select>

          <button
            onClick={handleSave}
            disabled={saving}
            className="inline-flex items-center space-x-1.5 px-4 py-2 bg-brand-600 hover:bg-brand-700 text-white text-xs font-bold rounded-lg shadow-sm transition disabled:opacity-50"
          >
            {saving ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
            <span>Save & Re-evaluate Marks</span>
          </button>
        </div>
      </div>

      {msg && (
        <div
          className={`px-4 py-3 rounded-xl text-sm flex items-start space-x-2.5 border ${
            msg.type === 'success'
              ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
              : 'bg-red-50 text-red-800 border-red-200'
          }`}
        >
          {msg.type === 'success' ? (
            <CheckCircle2 className="w-5 h-5 flex-shrink-0 text-emerald-600 mt-0.5" />
          ) : (
            <AlertCircle className="w-5 h-5 flex-shrink-0 text-red-600 mt-0.5" />
          )}
          <span>{msg.text}</span>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {criteria.map((item, idx) => (
          <div key={item.subject_id} className="bg-white p-5 rounded-2xl border border-slate-200 shadow-sm space-y-4">
            <div className="flex items-start justify-between">
              <div>
                <span className="text-xs font-bold font-mono text-brand-600 bg-brand-50 px-2 py-0.5 rounded">
                  {item.subject_code}
                </span>
                <h3 className="text-base font-bold text-slate-800 mt-1">{item.subject_name}</h3>
                <p className="text-xs text-slate-400">Department of Computer Science &bull; Semester {item.semester}</p>
              </div>
              <div className="p-2 rounded-xl bg-slate-50 text-slate-400">
                <BookOpen className="w-5 h-5" />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 pt-2 border-t border-slate-100">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Minimum Required Marks (Pass)
                </label>
                <div className="flex items-center space-x-2">
                  <input
                    type="number"
                    min="0"
                    max={typeof item.max_marks === 'number' && item.max_marks > 0 ? item.max_marks : undefined}
                    value={item.min_marks}
                    onChange={(e) => handleChange(idx, 'min_marks', e.target.value)}
                    className="w-full px-3 py-2 text-sm font-bold font-mono border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                  />
                  <span className="text-xs font-medium text-slate-400">Marks</span>
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Maximum Course Marks
                </label>
                <div className="flex items-center space-x-2">
                  <input
                    type="number"
                    min="1"
                    value={item.max_marks}
                    onChange={(e) => handleChange(idx, 'max_marks', e.target.value)}
                    className="w-full px-3 py-2 text-sm font-bold font-mono border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                  />
                  <span className="text-xs font-medium text-slate-400">Total</span>
                </div>
              </div>
            </div>

            <div className="bg-slate-50 px-3 py-2 rounded-lg text-[11px] text-slate-500 flex justify-between">
              <span>Required Passing Rate:</span>
              <span className="font-bold text-slate-700">
                {typeof item.max_marks === 'number' && item.max_marks > 0 && typeof item.min_marks === 'number'
                  ? ((item.min_marks / item.max_marks) * 100).toFixed(0)
                  : 0}%
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
