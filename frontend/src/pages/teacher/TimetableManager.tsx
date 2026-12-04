import React, { useState, useEffect } from 'react';
import { api } from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import {
  Calendar,
  Clock,
  MapPin,
  User,
  Plus,
  Trash2,
  AlertTriangle,
  CheckCircle,
  Eye,
  EyeOff,
  Edit,
  X,
  FileText
} from 'lucide-react';

interface RemedialSchedule {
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
  additional_instructions?: string;
  is_published: boolean;
  enrolled_student_count: number;
}

interface SubjectItem {
  id: number;
  code: string;
  name: string;
}

export const TimetableManager: React.FC = () => {
  const { user } = useAuth();
  const [schedules, setSchedules] = useState<RemedialSchedule[]>([]);
  const [subjects, setSubjects] = useState<SubjectItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);

  // Form state
  const [subjectId, setSubjectId] = useState<number>(1);
  const [facultyName, setFacultyName] = useState(user?.name || '');
  const [sessionDate, setSessionDate] = useState('2026-12-05');
  const [startTime, setStartTime] = useState('10:00 AM');
  const [endTime, setEndTime] = useState('11:00 AM');
  const [classroom, setClassroom] = useState('');
  const [instructions, setInstructions] = useState('');
  const [isPublished, setIsPublished] = useState(true);

  // Conflict warning state
  const [conflict, setConflict] = useState<{
    has_conflict: boolean;
    conflict_type?: string;
    message?: string;
    conflicts?: Array<{ conflict_type: string; message: string }>;
  } | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fetchSchedulesAndSubjects = async () => {
    setLoading(true);
    try {
      const [schedRes, subRes] = await Promise.all([
        api.get('/timetable?semester=5'),
        api.get('/teacher/subjects?semester=5'),
      ]);
      setSchedules(schedRes.data);
      setSubjects(subRes.data);
      if (subRes.data.length > 0 && !subjectId) {
        setSubjectId(subRes.data[0].id);
      }
    } catch (err) {
      console.error('Failed to load timetables', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchSchedulesAndSubjects();
  }, []);

  // Real-time conflict check
  useEffect(() => {
    if (!showModal) return;

    const timer = setTimeout(async () => {
      try {
        const query = editingId ? `?exclude_id=${editingId}` : '';
        const res = await api.post(`/timetable/check-conflicts${query}`, {
          subject_id: Number(subjectId),
          faculty_name: facultyName.trim(),
          session_date: sessionDate.trim(),
          start_time: startTime.trim(),
          end_time: endTime.trim(),
          classroom: classroom.trim(),
          room_number: classroom.trim(),
          additional_instructions: instructions,
          is_published: isPublished,
        });
        setConflict(res.data);
      } catch (e: any) {
        if (e.response?.data?.detail) {
          setErrorMsg(e.response.data.detail);
        }
      }
    }, 400);

    return () => clearTimeout(timer);
  }, [subjectId, facultyName, sessionDate, startTime, endTime, classroom, showModal, editingId]);

  const openCreateModal = () => {
    setEditingId(null);
    if (subjects.length > 0) setSubjectId(subjects[0].id);
    setFacultyName(user?.name || '');
    setSessionDate('2026-12-05');
    setStartTime('10:00 AM');
    setEndTime('11:00 AM');
    setClassroom('');
    setInstructions('');
    setIsPublished(true);
    setConflict(null);
    setErrorMsg(null);
    setShowModal(true);
  };

  const openEditModal = (item: RemedialSchedule) => {
    setEditingId(item.id);
    setSubjectId(item.subject_id);
    setFacultyName(item.faculty_name);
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

  const handleSaveSchedule = async () => {
    setErrorMsg(null);
    if (!classroom.trim()) {
      setErrorMsg('Please enter a room number.');
      return;
    }
    setSubmitting(true);

    try {
      const payload = {
        subject_id: Number(subjectId),
        faculty_name: facultyName.trim(),
        session_date: sessionDate.trim(),
        start_time: startTime.trim(),
        end_time: endTime.trim(),
        classroom: classroom.trim(),
        room_number: classroom.trim(),
        additional_instructions: instructions.trim(),
        is_published: isPublished,
      };
      if (editingId) {
        await api.put(`/timetable/${editingId}`, payload);
      } else {
        await api.post('/timetable', payload);
      }

      setShowModal(false);
      fetchSchedulesAndSubjects();
    } catch (err: any) {
      setErrorMsg(err.response?.data?.detail || 'Failed to save schedule.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleTogglePublish = async (id: number) => {
    try {
      await api.post(`/timetable/${id}/publish`);
      fetchSchedulesAndSubjects();
    } catch (err) {
      console.error('Failed to toggle publish', err);
    }
  };

  const handleDelete = async (id: number) => {
    if (!window.confirm('Are you sure you want to delete this remedial schedule?')) return;
    try {
      await api.delete(`/timetable/${id}`);
      fetchSchedulesAndSubjects();
    } catch (err) {
      console.error('Failed to delete schedule', err);
    }
  };

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200 flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Remedial Timetable Management</h1>
          <p className="text-sm text-slate-500 mt-1">
            Create, manage, and publish schedules. Automatic conflict detection prevents overlapping sessions.
          </p>
        </div>

        <button
          onClick={openCreateModal}
          className="inline-flex items-center space-x-1.5 px-4 py-2 bg-brand-600 hover:bg-brand-700 text-white text-xs font-bold rounded-lg shadow-sm transition"
        >
          <Plus className="w-4 h-4" />
          <span>New Remedial Class Session</span>
        </button>
      </div>

      {/* Grid of Schedules */}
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
                  item.is_published
                    ? 'bg-emerald-100 text-emerald-800'
                    : 'bg-amber-100 text-amber-800'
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
                  {item.session_date} {item.session_day ? `(${item.session_day})` : ''}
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
                <span>Faculty: <b>{item.faculty_name}</b></span>
              </div>
            </div>

            {item.additional_instructions && (
              <div className="bg-slate-50 p-2.5 rounded-lg text-xs text-slate-600 italic border border-slate-100">
                "{item.additional_instructions}"
              </div>
            )}

            <div className="pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
              <span className="text-slate-500 font-medium">
                Enrolled Students: <b className="text-slate-800">{item.enrolled_student_count}</b>
              </span>
              <div className="flex items-center space-x-2">
                <button
                  onClick={() => openEditModal(item)}
                  className="p-1 text-slate-500 hover:text-brand-700 transition"
                  title="Edit Session"
                >
                  <Edit className="w-4 h-4" />
                </button>
                <button
                  onClick={() => handleTogglePublish(item.id)}
                  className={`px-2.5 py-1 rounded-md text-xs font-semibold border transition ${
                    item.is_published
                      ? 'border-slate-300 text-slate-700 hover:bg-slate-100'
                      : 'bg-emerald-600 text-white hover:bg-emerald-700'
                  }`}
                  title={item.is_published ? 'Unpublish schedule' : 'Publish schedule to students'}
                >
                  {item.is_published ? 'Unpublish' : 'Publish'}
                </button>
                <button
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

      {/* Create Modal */}
      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
          <div className="bg-white rounded-2xl max-w-lg w-full p-6 shadow-2xl border border-slate-100 space-y-4">
            <div className="flex justify-between items-center border-b border-slate-100 pb-3">
              <h2 className="text-lg font-bold text-slate-900">Schedule Remedial Class</h2>
              <button onClick={() => setShowModal(false)} className="text-slate-400 hover:text-slate-600">
                <X className="w-5 h-5" />
              </button>
            </div>

            {errorMsg && (
              <div className="p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-xs flex items-center space-x-2">
                <AlertTriangle className="w-4 h-4 flex-shrink-0" />
                <span>{errorMsg}</span>
              </div>
            )}

            {/* Live Timetable Conflict Alert */}
            {conflict?.has_conflict && (
              <div className="p-3.5 bg-red-50 border border-red-300 text-red-900 rounded-xl text-xs space-y-1.5">
                <div className="font-bold flex items-center space-x-1.5 text-red-800">
                  <AlertTriangle className="w-4 h-4 text-red-600" />
                  <span>Timetable Conflict Detected (Cannot Save)</span>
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

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Faculty Name</label>
                <input
                  type="text"
                  value={facultyName}
                  onChange={(e) => setFacultyName(e.target.value)}
                  placeholder="Prof. Rajesh Sharma"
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
                <label className="block font-semibold text-slate-700 mb-1">Session Date</label>
                <input
                  type="date"
                  value={sessionDate}
                  onChange={(e) => setSessionDate(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Start Time</label>
                  <input
                    type="text"
                    value={startTime}
                    onChange={(e) => setStartTime(e.target.value)}
                    placeholder="10:00 AM"
                    className="w-full px-2 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">End Time</label>
                  <input
                    type="text"
                    value={endTime}
                    onChange={(e) => setEndTime(e.target.value)}
                    placeholder="11:00 AM"
                    className="w-full px-2 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                  />
                </div>
              </div>

              <div className="sm:col-span-2">
                <label className="block font-semibold text-slate-700 mb-1">Additional Instructions (Optional)</label>
                <textarea
                  rows={2}
                  value={instructions}
                  onChange={(e) => setInstructions(e.target.value)}
                  placeholder="e.g. Please bring textbook Chapter 4 and previous question papers."
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
              </div>

              <div className="sm:col-span-2 flex items-center space-x-2">
                <input
                  type="checkbox"
                  id="publishCheck"
                  checked={isPublished}
                  onChange={(e) => setIsPublished(e.target.checked)}
                  className="rounded text-brand-600 focus:ring-brand-500 h-4 w-4"
                />
                <label htmlFor="publishCheck" className="text-xs font-medium text-slate-700 cursor-pointer">
                  Publish immediately (Visible to eligible enrolled students)
                </label>
              </div>
            </div>

            <div className="flex justify-end space-x-2 pt-3 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setShowModal(false)}
                className="px-4 py-2 border border-slate-300 rounded-lg text-xs font-semibold text-slate-700 hover:bg-slate-50 transition"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={submitting || Boolean(conflict?.has_conflict)}
                onClick={handleSaveSchedule}
                className="px-5 py-2 bg-brand-600 hover:bg-brand-700 text-white rounded-lg text-xs font-bold transition shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {submitting ? 'Saving...' : editingId ? 'Save Changes' : 'Save & Publish Session'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
