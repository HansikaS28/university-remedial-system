import React, { useState, useEffect } from 'react';
import { api } from '../../api/client';
import { BookOpen, CheckCircle, AlertTriangle, TrendingDown, Award } from 'lucide-react';

interface MarkDetail {
  subject_code: string;
  subject_name: string;
  marks_obtained: number;
  max_marks: number;
  min_criteria: number;
  status: string;
}

export const StudentMarks: React.FC = () => {
  const [marks, setMarks] = useState<MarkDetail[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchMarks = async () => {
      try {
        const res = await api.get('/student/marks');
        setMarks(res.data);
      } catch (err) {
        console.error('Failed to load marks', err);
      } finally {
        setLoading(false);
      }
    };
    fetchMarks();
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96">
        <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-emerald-600"></div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200">
        <h1 className="text-2xl font-bold text-slate-900">Academic Marks & Eligibility Verification</h1>
        <p className="text-sm text-slate-500 mt-1">
          Detailed marks breakdown evaluated against official department passing thresholds.
        </p>
      </div>

      {/* Main Table Card */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="p-5 border-b border-slate-200 flex justify-between items-center">
          <div>
            <h2 className="text-base font-bold text-slate-900">Official Course Marks Sheet</h2>
            <p className="text-xs text-slate-500">Passing requirement: minimum threshold defined per subject</p>
          </div>
          <div className="flex items-center space-x-3 text-xs">
            <span className="flex items-center space-x-1">
              <span className="w-3 h-3 rounded-full bg-emerald-500 inline-block"></span>
              <span className="text-slate-600 font-medium">Eligible</span>
            </span>
            <span className="flex items-center space-x-1">
              <span className="w-3 h-3 rounded-full bg-red-500 inline-block"></span>
              <span className="text-slate-600 font-medium">Remedial Required</span>
            </span>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-600 uppercase font-semibold border-b border-slate-200">
              <tr>
                <th className="px-6 py-3.5">Subject</th>
                <th className="px-6 py-3.5 text-center">Marks Obtained</th>
                <th className="px-6 py-3.5 text-center">Minimum Criteria</th>
                <th className="px-6 py-3.5 text-center">Performance Indicator</th>
                <th className="px-6 py-3.5 text-center">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {marks.map((m) => {
                const isRem = m.status === 'REMEDIAL REQUIRED';
                const percentage = m.max_marks > 0 ? (m.marks_obtained / m.max_marks) * 100 : 0;
                return (
                  <tr key={m.subject_code} className={`transition ${isRem ? 'bg-red-50/20' : 'hover:bg-slate-50/70'}`}>
                    <td className="px-6 py-4">
                      <div className="font-bold text-slate-900 text-sm">{m.subject_code}</div>
                      <div className="text-xs text-slate-500">{m.subject_name}</div>
                    </td>

                    <td className="px-6 py-4 text-center font-mono font-bold text-base">
                      <span className={isRem ? 'text-red-600' : 'text-emerald-700'}>
                        {m.marks_obtained}
                      </span>
                      <span className="text-xs text-slate-400 font-normal"> / {m.max_marks}</span>
                    </td>

                    <td className="px-6 py-4 text-center font-mono font-semibold text-slate-600 text-sm">
                      {m.min_criteria} marks
                    </td>

                    <td className="px-6 py-4 text-center">
                      <div className="w-32 mx-auto space-y-1">
                        <div className="w-full bg-slate-200 rounded-full h-2 overflow-hidden">
                          <div
                            className={`h-2 rounded-full ${isRem ? 'bg-red-500' : 'bg-emerald-500'}`}
                            style={{ width: `${Math.min(100, percentage)}%` }}
                          ></div>
                        </div>
                        <div className="text-[10px] text-slate-400 font-mono">
                          {percentage.toFixed(0)}% scored
                        </div>
                      </div>
                    </td>

                    <td className="px-6 py-4 text-center whitespace-nowrap">
                      {isRem ? (
                        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-red-100 text-red-800 border border-red-200 shadow-sm">
                          <AlertTriangle className="w-3.5 h-3.5 text-red-600 shrink-0" aria-hidden="true" />
                          <span>REMEDIAL REQUIRED</span>
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-800 border border-emerald-200 shadow-sm">
                          <CheckCircle className="w-3.5 h-3.5 text-emerald-600 shrink-0" aria-hidden="true" />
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
