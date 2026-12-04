import React, { useEffect, useState } from 'react';
import { api } from '../../api/client';
import {
  Calendar,
  Clock,
  MapPin,
  User,
  Plus,
  Edit,
  Trash2,
  AlertTriangle,
  Eye,
  EyeOff,
  X,
  Shield,
} from 'lucide-react';

interface AdminScheduleItem {
  id: number;
  subject_id: number;
  subject_code: string;
  subject_name: string;
  teacher_id?: number | null;
  faculty_name: string;
  session_date: string;
  session_day?: string | null;
  start_time: string;
  end_time: string;
  classroom: string;
  room_number?: string | null;
  additional_instructions?: string | null;
  is_published: boolean;
  enrolled_student_count: number;
}

interface SubjectOption {
  id: number;
  code: string;
  name: string;
  semester: number;
}

interface TeacherOption {
  id: number;
  name: string;
  employee_id?: string | null;
  department: string;
}

interface ConflictDetail {
  conflict_type: string;
  message: string;
  conflicting_class_id?: number | null;
  affected_students?: string[];
}

interface ConflictWarning {
  has_conflict: boolean;
  conflict_type?: string;
  message?: string;
  conflicts?: ConflictDetail[];
}

function getDayName(dateStr: string): string {
  if (!dateStr) return '-';
  const parsed = new Date(`${dateStr}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return '-';
  return parsed.toLocaleDateString('en-US', { weekday: 'long' });
}

export const AdminTimetable: React.FC = () => {
  const [schedules, setSchedules] = useState<AdminScheduleItem[]>([]);
  const [subjects, setSubjects] = useState<SubjectOption[]>([]);
  const [teachers, setTeachers] = useState<TeacherOption[]>([]);
  const [loading, setLoading] = useState(true);

  const [filterFacultyId, setFilterFacultyId] = useState<string>('');
  const [filterSubjectId, setFilterSubjectId] = useState<string>('');
  const [filterDate, setFilterDate] = useState<string>('');

  const [showModal, setShowModal] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [subjectId, setSubjectId] = useState<number>(0);
  const [teacherId, setTeacherId] = useState<number>(0);
  const [sessionDate, setSessionDate] = useState('2026-12-10');
  const [startTime, setStartTime] = useState('10:00 AM');
  const [endTime, setEndTime] = useState('11:00 AM');
  const [classroom, setClassroom] = useState('');
  const [instructions, setInstructions] = useState('');
  const [isPublished, setIsPublished] = useState(true);

  const [conflict, setConflict] = useState<ConflictWarning | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fetchAll = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ semester: '5' });
      if (filterFacultyId) params.append('teacher_id', filterFacultyId);
      if (filterSubjectId) params.append('subject_id', filterSubjectId);
      if (filterDate) params.append('date', filterDate);

      const [schedRes, subRes, teachRes] = await Promise.all([
        api.get(`/admin/timetable?${params.toString()}`),
        api.get('/admin/subjects?semester=5'),
        api.get('/admin/teachers?semester=5'),
      ]);
      setSchedules(schedRes.data);
      setSubjects(subRes.data);
      setTeachers(teachRes.data);
      if (subRes.data.length > 0 && subjectId === 0) {
        setSubjectId(subRes.data[0].id);
      }
      if (teachRes.data.length > 0 && teacherId === 0) {
        setTeacherId(teachRes.data[0].id);
      }
    } catch (err) {
      console.error('Failed to load centralized timetable', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAll();
  }, [filterFacultyId, filterSubjectId, filterDate]);

  useEffect(() => {
    if (!showModal || !subjectId) return;

    const timer = setTimeout(async () => {
      try {
        const selectedTeacher = teachers.find((t) => t.id === Number(teacherId));
        const query = editingId ? `?exclude_id=${editingId}` : '';
        const res = await api.post(`/admin/timetable/check-conflicts${query}`, {
          subject_id: Number(subjectId),
          teacher_id: teacherId ? Number(teacherId) : null,
          faculty_name: selectedTeacher ? selectedTeacher.name : '',
          session_date: sessionDate.trim(),
          start_time: startTime.trim(),
          end_time: endTime.trim(),
          classroom: classroom.trim(),
          additional_instructions: instructions,
          is_published: isPublished,
        });
        setConflict(res.data);
        setErrorMsg(null);
      } catch (err: any) {
        setConflict(null);
        if (err.response?.data?.detail) {
          setErrorMsg(err.response.data.detail);
        }
      }
    }, 350);

    return () => clearTimeout(timer);
  }, [showModal, editingId, subjectId, teacherId, sessionDate, startTime, endTime, classroom]);

  const openCreateModal = () => {
    setEditingId(null);
    setSubjectId(subjects[0]?.id || 0);
    setTeacherId(teachers[0]?.id || 0);
    setSessionDate('2026-12-10');
    setStartTime('10:00 AM');
    setEndTime('11:00 AM');
    setClassroom('');
    setInstructions('');
    setIsPublished(true);
    setConflict(null);
    setErrorMsg(null);
    setShowModal(true);
  };

  const openEditModal = (item: AdminScheduleItem) => {
    setEditingId(item.id);
    setSubjectId(item.subject_id);
    setTeacherId(item.teacher_id || teachers[0]?.id || 0);
    setSessionDate(item.session_date);
    setStartTime(item.start_time);
    setEndTime(item.end_time);
    setClassroom(item.room_number || item.classroom);
    setInstructions(item.additional_instructions || '');
    setIsPublished(item.is_published);
    setConflict(null);
    setErrorMsg(null);
    setShowModal(true);
  };

  const handleSave = async () => {
    setErrorMsg(null);
    if (!subjectId || !teacherId) {
      setErrorMsg('Please select both a subject and an approved faculty member.');
      return;
    }
    if (!classroom.trim()) {
      setErrorMsg('Please enter a room number.');
      return;
    }
    const selectedTeacher = teachers.find((t) => t.id === Number(teacherId));
    setSubmitting(true);
    try {
      const payload = {
        subject_id: Number(subjectId),
        teacher_id: Number(teacherId),
        faculty_name: selectedTeacher ? selectedTeacher.name : '',
        session_date: sessionDate.trim(),
        start_time: startTime.trim(),
        end_time: endTime.trim(),
        classroom: classroom.trim(),
        room_number: classroom.trim(),
        additional_instructions: instructions.trim() || null,
        is_published: isPublished,
      };
      if (editingId) {
        await api.put(`/admin/timetable/${editingId}`, payload);
      } else {
        await api.post('/admin/timetable', payload);
      }
      setShowModal(false);
      fetchAll();
    } catch (err: any) {
      setErrorMsg(err.response?.data?.detail || 'Failed to save remedial schedule.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleTogglePublish = async (id: number) => {
    try {
      await api.post(`/admin/timetable/${id}/publish`);
      fetchAll();
    } catch (err) {
      console.error('Publish toggle failed', err);
    }
  };

  const handleDelete = async (id: number) => {
    if (!window.confirm('Are you sure you want to remove this remedial session?')) return;
    try {
      await api.delete(`/admin/timetable/${id}`);
      fetchAll();
    } catch (err) {
      console.error('Delete schedule failed', err);
    }
  };

  return (
    <div className="space-y-6">
      <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200 flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div>
          <div className="inline-flex items-center space-x-1.5 text-xs font-semibold text-purple-700 bg-purple-50 border border-purple-200 px-2.5 py-0.5 rounded-full mb-2">
            <Shield className="w-3.5 h-3.5" />
            <span>Centralized University Timetable</span>
          </div>
          <h1 className="text-2xl font-bold text-slate-900">University Remedial Timetable Manager</h1>
          <p className="text-sm text-slate-500 mt-1">
            Assign or reassign approved faculty, adjust dates and timings, and prevent student, faculty, and room overlaps.
          </p>
        </div>

        <button
          type="button"
          onClick={openCreateModal}
          className="inline-flex items-center space-x-1.5 px-4 py-2.5 bg-brand-600 hover:bg-brand-700 text-white text-xs font-bold rounded-lg shadow-sm transition"
        >
          <Plus className="w-4 h-4" />
          <span>Schedule Remedial Session</span>
        </button>
      </div>

      {/* Filters */}
      <div className="bg-white p-4 rounded-2xl border border-slate-200 shadow-sm grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
        <select
          aria-label="Filter timetable by faculty"
          value={filterFacultyId}
          onChange={(e) => setFilterFacultyId(e.target.value)}
          className="px-3 py-2 border border-slate-300 rounded-lg text-slate-700 focus:outline-none focus:ring-2 focus:ring-brand-500"
        >
          <option value="">All Faculty Members</option>
          {teachers.map((t) => (
            <option key={t.id} value={t.id}>
              {t.name} ({t.employee_id || t.department})
            </option>
          ))}
        </select>

        <select
          aria-label="Filter timetable by subject"
          value={filterSubjectId}
          onChange={(e) => setFilterSubjectId(e.target.value)}
          className="px-3 py-2 border border-slate-300 rounded-lg text-slate-700 focus:outline-none focus:ring-2 focus:ring-brand-500"
        >
          <option value="">All Subjects</option>
          {subjects.map((s) => (
            <option key={s.id} value={s.id}>
              {s.code} - {s.name}
            </option>
          ))}
        </select>

        <input
          type="date"
          aria-label="Filter timetable by date"
          value={filterDate}
          onChange={(e) => setFilterDate(e.target.value)}
          className="px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
        />
      </div>

      {loading ? (
        <div className="flex items-center justify-center h-64">
          <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-brand-600"></div>
        </div>
      ) : schedules.length === 0 ? (
        <div className="bg-white p-10 rounded-2xl border border-slate-200 text-center text-sm text-slate-500">
          No remedial timetable sessions found for the current filters.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {schedules.map((item) => (
            <div
              key={item.id}
              className={`bg-white rounded-2xl border p-5 shadow-sm space-y-4 transition ${
                item.is_published ? 'border-slate-200' : 'border-amber-200 bg-amber-50/20'
              }`}
            >
              <div className="flex justify-between items-start">
                <div>
                  <span className="text-xs font-mono font-bold text-brand-600 bg-brand-50 px-2 py-0.5 rounded">
                    {item.subject_code}
                  </span>
                  <h3 className="text-base font-bold text-slate-800 mt-1">{item.subject_name}</h3>
                </div>
                <span
                  className={`inline-flex items-center space-x-1 text-[11px] font-bold px-2 py-0.5 rounded-full ${
                    item.is_published ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'
                  }`}
                >
                  {item.is_published ? <Eye className="w-3 h-3" /> : <EyeOff className="w-3 h-3" />}
                  <span>{item.is_published ? 'Published' : 'Draft'}</span>
                </span>
              </div>

              <div className="space-y-2 text-xs text-slate-600">
                <div className="flex items-center space-x-2">
                  <Calendar className="w-4 h-4 text-slate-400" />
                  <span className="font-semibold">
                    {item.session_date} ({item.session_day || getDayName(item.session_date)})
                  </span>
                </div>
                <div className="flex items-center space-x-2">
                  <Clock className="w-4 h-4 text-slate-400" />
                  <span>
                    {item.start_time} - {item.end_time}
                  </span>
                </div>
                <div className="flex items-center space-x-2">
                  <MapPin className="w-4 h-4 text-slate-400" />
                  <span>Room Number: <b>{item.room_number || item.classroom}</b></span>
                </div>
                <div className="flex items-center space-x-2">
                  <User className="w-4 h-4 text-slate-400" />
                  <span>Assigned Faculty: <b>{item.faculty_name}</b></span>
                </div>
              </div>

              <div className="pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
                <span className="text-slate-500">
                  Enrolled: <b className="text-slate-800">{item.enrolled_student_count}</b>
                </span>
                <div className="flex items-center space-x-1.5">
                  <button
                    type="button"
                    onClick={() => openEditModal(item)}
                    className="inline-flex items-center space-x-1 px-2.5 py-1 bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold rounded-md transition"
                  >
                    <Edit className="w-3.5 h-3.5" />
                    <span>Edit / Reassign</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleTogglePublish(item.id)}
                    className={`px-2.5 py-1 rounded-md font-semibold border transition ${
                      item.is_published
                        ? 'border-slate-300 text-slate-700 hover:bg-slate-100'
                        : 'bg-emerald-600 text-white hover:bg-emerald-700'
                    }`}
                  >
                    {item.is_published ? 'Unpublish' : 'Publish'}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDelete(item.id)}
                    className="p-1 text-slate-400 hover:text-red-600 transition"
                    title="Delete Session"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
          <div className="bg-white rounded-2xl max-w-lg w-full p-6 shadow-2xl border border-slate-100 space-y-4">
            <div className="flex justify-between items-center border-b border-slate-100 pb-3">
              <h2 className="text-lg font-bold text-slate-900">
                {editingId ? 'Edit / Reassign Remedial Session' : 'Schedule University Remedial Session'}
              </h2>
              <button type="button" onClick={() => setShowModal(false)} className="text-slate-400 hover:text-slate-600">
                <X className="w-5 h-5" />
              </button>
            </div>

            {errorMsg && (
              <div className="p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-xs flex items-start space-x-2">
                <AlertTriangle className="w-4 h-4 flex-shrink-0 mt-0.5" />
                <span>{errorMsg}</span>
              </div>
            )}

            {conflict?.has_conflict && (
              <div className="p-3.5 bg-red-50 border border-red-300 text-red-900 rounded-xl text-xs space-y-2">
                <div className="font-bold flex items-center space-x-1.5 text-red-800">
                  <AlertTriangle className="w-4 h-4 text-red-600" />
                  <span>Schedule Conflict Detected (Cannot Save)</span>
                </div>
                <ul className="list-disc pl-4 space-y-1">
                  {(conflict.conflicts && conflict.conflicts.length > 0
                    ? conflict.conflicts
                    : [{ conflict_type: conflict.conflict_type || 'CONFLICT', message: conflict.message || '' }]
                  ).map((c, idx) => (
                    <li key={idx}>
                      <b>{c.conflict_type}:</b> {c.message}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <div className="sm:col-span-2">
                <label className="block font-semibold text-slate-700 mb-1">Subject</label>
                <select
                  value={subjectId}
                  onChange={(e) => setSubjectId(Number(e.target.value))}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                >
                  {subjects.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.code} - {s.name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="sm:col-span-2">
                <label className="block font-semibold text-slate-700 mb-1">Assigned Faculty (Approved Teachers)</label>
                <select
                  value={teacherId}
                  onChange={(e) => setTeacherId(Number(e.target.value))}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                >
                  {teachers.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name} ({t.employee_id || t.department})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Session Date <span className="text-brand-600 font-normal">({getDayName(sessionDate)})</span>
                </label>
                <input
                  type="date"
                  value={sessionDate}
                  onChange={(e) => setSessionDate(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Room Number</label>
                <input
                  type="text"
                  value={classroom}
                  onChange={(e) => setClassroom(e.target.value)}
                  placeholder="e.g. Room 204"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Start Time</label>
                <input
                  type="text"
                  value={startTime}
                  onChange={(e) => setStartTime(e.target.value)}
                  placeholder="10:00 AM"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">End Time</label>
                <input
                  type="text"
                  value={endTime}
                  onChange={(e) => setEndTime(e.target.value)}
                  placeholder="11:00 AM"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              <div className="sm:col-span-2">
                <label className="block font-semibold text-slate-700 mb-1">Instructions (Optional)</label>
                <textarea
                  rows={2}
                  value={instructions}
                  onChange={(e) => setInstructions(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              <div className="sm:col-span-2 flex items-center space-x-2">
                <input
                  type="checkbox"
                  id="adminPublishCheck"
                  checked={isPublished}
                  onChange={(e) => setIsPublished(e.target.checked)}
                  className="rounded text-brand-600 focus:ring-brand-500 h-4 w-4"
                />
                <label htmlFor="adminPublishCheck" className="text-xs font-medium text-slate-700 cursor-pointer">
                  Publish schedule (visible to enrolled remedial students)
                </label>
              </div>
            </div>

            <div className="flex justify-end space-x-2 pt-3 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setShowModal(false)}
                className="px-4 py-2 border border-slate-300 rounded-lg text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={submitting || Boolean(conflict?.has_conflict)}
                onClick={handleSave}
                className="px-5 py-2 bg-brand-600 hover:bg-brand-700 text-white rounded-lg text-xs font-bold transition shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {submitting ? 'Saving...' : editingId ? 'Save Changes' : 'Save Remedial Schedule'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
