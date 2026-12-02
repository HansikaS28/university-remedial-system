import React, { useState, useEffect } from 'react';
import { api } from '../../api/client';
import {
  Users,
  FileSpreadsheet,
  FileText,
  Search,
  Filter,
  AlertCircle,
  AlertTriangle,
  CheckCircle,
  Calendar,
  ArrowRight,
  TrendingDown
} from 'lucide-react';
import { Link } from 'react-router-dom';

interface RemedialStudent {
  student_id: number;
  usn: string;
  name: string;
  department: string;
  semester: number;
  marks_obtained: number;
  max_marks: number;
  min_criteria: number;
  deficit: number;
}

interface SubjectRemedialList {
  subject_code: string;
  subject_name: string;
  min_criteria: number;
  max_marks?: number;
  total_remedial_students: number;
  students: RemedialStudent[];
}

export const RemedialLists: React.FC = () => {
  const [lists, setLists] = useState<SubjectRemedialList[]>([]);
  const [activeTab, setActiveTab] = useState<string>('ALL');
  const [search, setSearch] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    const fetchLists = async () => {
      setLoading(true);
      try {
        const res = await api.get('/teacher/remedial-lists?semester=5');
        setLists(res.data);
      } catch (err) {
        console.error('Failed to load remedial lists', err);
      } finally {
        setLoading(false);
      }
    };
    fetchLists();
  }, []);

  const handleExport = async (format: 'excel' | 'pdf') => {
    try {
      const subjectParam = activeTab !== 'ALL' ? `&subject=${activeTab}` : '';
      const endpoint = `/teacher/export/${format}?semester=5${subjectParam}`;
      const res = await api.get(endpoint, { responseType: 'blob' });
      const mime = format === 'excel'
        ? 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        : 'application/pdf';
      const blob = new Blob([res.data], { type: mime });
      const downloadUrl = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = downloadUrl;
      a.download = `Remedial_Students_${activeTab}_Sem_5.${format === 'excel' ? 'xlsx' : 'pdf'}`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      window.URL.revokeObjectURL(downloadUrl);
    } catch (err) {
      console.error('Failed to export remedial list', err);
    }
  };

  const allRemedialStudents = lists.flatMap((l) =>
    l.students.map((s) => ({ ...s, subject_code: l.subject_code, subject_name: l.subject_name }))
  );

  const displayedList =
    activeTab === 'ALL'
      ? allRemedialStudents
      : lists.find((l) => l.subject_code === activeTab)?.students.map((s) => ({
          ...s,
          subject_code: activeTab,
          subject_name: lists.find((l) => l.subject_code === activeTab)?.subject_name || activeTab,
        })) || [];

  const filteredStudents = displayedList.filter(
    (s) =>
      s.usn.toLowerCase().includes(search.toLowerCase()) ||
      s.name.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200 flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Subject-Wise Remedial Rosters</h1>
          <p className="text-sm text-slate-500 mt-1">
            Automated segregation of students scoring below minimum passing criteria.
          </p>
        </div>

        <div className="flex items-center space-x-2">
          <button
            onClick={() => handleExport('excel')}
            className="inline-flex items-center space-x-1.5 px-3.5 py-2 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold rounded-lg shadow-sm transition"
          >
            <FileSpreadsheet className="w-4 h-4" />
            <span>Export Excel</span>
          </button>
          <button
            onClick={() => handleExport('pdf')}
            className="inline-flex items-center space-x-1.5 px-3.5 py-2 bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold rounded-lg shadow-sm transition"
          >
            <FileText className="w-4 h-4" />
            <span>Export Official PDF</span>
          </button>
        </div>
      </div>

      {/* Subject Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-2">
        <button
          onClick={() => setActiveTab('ALL')}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center space-x-2 ${
            activeTab === 'ALL'
              ? 'bg-brand-900 text-white shadow'
              : 'bg-white text-slate-600 hover:bg-slate-100 border border-slate-200'
          }`}
        >
          <span>Master Roster (All Subjects)</span>
          <span className="bg-white/20 text-white px-2 py-0.5 rounded-full text-[10px]">
            {allRemedialStudents.length}
          </span>
        </button>

        {lists.map((l) => (
          <button
            key={l.subject_code}
            onClick={() => setActiveTab(l.subject_code)}
            className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center space-x-2 ${
              activeTab === l.subject_code
                ? 'bg-brand-600 text-white shadow'
                : 'bg-white text-slate-600 hover:bg-slate-100 border border-slate-200'
            }`}
          >
            <span>{l.subject_code}</span>
            <span
              className={`px-2 py-0.5 rounded-full text-[10px] ${
                activeTab === l.subject_code ? 'bg-white/20 text-white' : 'bg-red-100 text-red-700 font-bold'
              }`}
            >
              {l.total_remedial_students}
            </span>
          </button>
        ))}
      </div>

      {/* Roster Table Card */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="p-5 border-b border-slate-200 flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
          <div>
            <h2 className="text-base font-bold text-slate-900">
              {activeTab === 'ALL'
                ? 'Master Remedial Student Roster'
                : `${activeTab} Remedial Class Enrollees`}
            </h2>
            <p className="text-xs text-slate-500">
              {filteredStudents.length} student records requiring academic intervention
            </p>
          </div>

          <div className="flex items-center space-x-3 w-full sm:w-auto">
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
            <Link
              to="/teacher/timetable"
              className="inline-flex items-center space-x-1 px-3 py-1.5 bg-brand-50 text-brand-700 hover:bg-brand-100 text-xs font-semibold rounded-lg border border-brand-200 transition"
            >
              <Calendar className="w-3.5 h-3.5" />
              <span>Schedule Class</span>
            </Link>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-700 uppercase font-semibold border-b border-slate-200 tracking-wider">
              <tr>
                <th className="px-5 py-3.5 text-left">USN</th>
                <th className="px-5 py-3.5 text-left">Student Name</th>
                <th className="px-5 py-3.5 text-left">Department</th>
                <th className="px-5 py-3.5 text-left">Remedial Subject</th>
                <th className="px-5 py-3.5 text-center">Marks Obtained</th>
                <th className="px-5 py-3.5 text-center">Passing Criteria</th>
                <th className="px-5 py-3.5 text-center">Deficit</th>
                <th className="px-5 py-3.5 text-center">Intervention</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-5 py-12 text-center text-slate-400">
                    <div className="flex flex-col items-center justify-center space-y-2">
                      <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-brand-600"></div>
                      <span className="text-xs font-medium">Loading remedial rosters...</span>
                    </div>
                  </td>
                </tr>
              ) : filteredStudents.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-5 py-12 text-center text-slate-400">
                    <div className="flex flex-col items-center justify-center space-y-2">
                      <Users className="w-8 h-8 text-slate-300" />
                      <span className="text-sm font-semibold text-slate-600">No Remedial Students Found</span>
                      <span className="text-xs text-slate-400">All students have met or exceeded the passing criteria for this selection.</span>
                    </div>
                  </td>
                </tr>
              ) : (
                filteredStudents.map((s, idx) => {
                  const passingCriteria = s.min_criteria ?? 40;
                  const marksObtained = s.marks_obtained ?? 0;
                  // Deficit = Passing Criteria - Marks Obtained
                  const calculatedDeficit = Math.max(0, Math.round((passingCriteria - marksObtained) * 100) / 100);

                  return (
                    <tr
                      key={`${s.student_id}-${s.subject_code}-${idx}`}
                      className="hover:bg-slate-50/80 transition-colors"
                    >
                      <td className="px-5 py-3.5 font-mono font-bold text-slate-900 whitespace-nowrap">
                        {s.usn}
                      </td>
                      <td className="px-5 py-3.5 font-semibold text-slate-800 whitespace-nowrap">
                        {s.name}
                      </td>
                      <td className="px-5 py-3.5 text-slate-500 whitespace-nowrap">
                        {s.department} <span className="text-slate-400 text-xs">(Sem {s.semester})</span>
                      </td>
                      <td className="px-5 py-3.5 whitespace-nowrap">
                        <div className="inline-flex items-center gap-1.5">
                          <span className="px-2.5 py-0.5 rounded-md font-bold text-xs bg-slate-100 text-slate-800 border border-slate-200">
                            {s.subject_code}
                          </span>
                          {s.subject_name && s.subject_name !== s.subject_code && (
                            <span className="text-xs text-slate-500 hidden sm:inline">
                              {s.subject_name}
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="px-5 py-3.5 text-center whitespace-nowrap">
                        <span className="font-mono font-bold text-red-600 bg-red-50/80 px-2.5 py-1 rounded border border-red-200">
                          {marksObtained} / {s.max_marks}
                        </span>
                      </td>
                      <td className="px-5 py-3.5 text-center font-medium text-slate-600 whitespace-nowrap">
                        <span className="font-mono">{passingCriteria} marks</span>
                      </td>
                      <td className="px-5 py-3.5 text-center whitespace-nowrap">
                        <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold bg-rose-50 text-rose-700 border border-rose-200 shadow-sm">
                          <TrendingDown className="w-3.5 h-3.5 text-rose-500 shrink-0" aria-hidden="true" />
                          <span className="font-mono font-bold">{calculatedDeficit} marks</span>
                        </div>
                      </td>
                      <td className="px-5 py-3.5 text-center whitespace-nowrap">
                        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-red-100 text-red-800 border border-red-200 shadow-sm">
                          <AlertTriangle className="w-3.5 h-3.5 text-red-600 shrink-0" aria-hidden="true" />
                          <span>REMEDIAL REQUIRED</span>
                        </span>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
