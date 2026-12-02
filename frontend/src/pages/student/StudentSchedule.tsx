import React, { useState, useEffect } from 'react';
import { api } from '../../api/client';
import {
  Calendar,
  Clock,
  MapPin,
  User,
  CheckCircle2,
  Clock3,
  Award,
  AlertCircle,
  FileText,
  Sparkles
} from 'lucide-react';

interface RemedialSession {
  id: number;
  subject_code: string;
  subject_name: string;
  faculty_name: string;
  session_date: string;
  start_time: string;
  end_time: string;
  classroom: string;
  additional_instructions: string;
}

interface ScheduleResponse {
  status: 'ALL_ELIGIBLE' | 'SCHEDULED' | 'SCHEDULE_PENDING' | 'NO_RECORDS';
  message: string;
  schedules: RemedialSession[];
  remedial_subjects?: string[];
}

export const StudentSchedule: React.FC = () => {
  const [data, setData] = useState<ScheduleResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchSchedule = async () => {
      try {
        const res = await api.get('/student/schedule');
        setData(res.data);
      } catch (err) {
        console.error('Failed to load remedial schedule', err);
      } finally {
        setLoading(false);
      }
    };
    fetchSchedule();
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96">
        <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-emerald-600"></div>
      </div>
    );
  }

  if (!data) {
    return null;
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200">
        <h1 className="text-2xl font-bold text-slate-900">Personal Remedial Class Timetable</h1>
        <p className="text-sm text-slate-500 mt-1">
          Authorized schedule for remedial and tutorial review sessions published by faculty.
        </p>
      </div>

      {/* Case 0: No Academic Records */}
      {data.status === 'NO_RECORDS' && (
        <div className="bg-slate-50 border border-slate-200 rounded-3xl p-8 sm:p-10 text-center max-w-2xl mx-auto shadow-sm space-y-3">
          <div className="mx-auto w-14 h-14 rounded-full bg-slate-200 text-slate-600 flex items-center justify-center">
            <AlertCircle className="w-7 h-7" />
          </div>
          <h2 className="text-xl font-bold text-slate-800">No Academic Marks Published Yet</h2>
          <p className="text-slate-600 text-sm max-w-lg mx-auto">{data.message}</p>
        </div>
      )}

      {/* Case 1: Fully Eligible Student */}
      {data.status === 'ALL_ELIGIBLE' && (
        <div className="bg-emerald-50 border-2 border-emerald-300 rounded-3xl p-8 sm:p-12 text-center max-w-2xl mx-auto shadow-sm space-y-4">
          <div className="mx-auto w-16 h-16 rounded-full bg-emerald-600 text-white flex items-center justify-center shadow-md">
            <Award className="w-9 h-9" />
          </div>
          <h2 className="text-2xl font-extrabold text-emerald-950 tracking-tight">
            Congratulations! You are eligible in all subjects.
          </h2>
          <p className="text-emerald-800 text-sm max-w-lg mx-auto leading-relaxed">
            No remedial classes are assigned. You have met or exceeded all passing thresholds across all evaluated courses. Keep up the excellent academic performance!
          </p>
          <div className="inline-flex items-center space-x-1.5 text-xs font-semibold text-emerald-700 bg-emerald-100 px-3.5 py-1.5 rounded-full">
            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
            <span>Zero Remedial Requirements &bull; Semester 5</span>
          </div>
        </div>
      )}

      {/* Case 2: Schedule Pending */}
      {data.status === 'SCHEDULE_PENDING' && (
        <div className="bg-amber-50 border-2 border-amber-300 rounded-3xl p-8 sm:p-10 text-center max-w-2xl mx-auto shadow-sm space-y-4">
          <div className="mx-auto w-16 h-16 rounded-full bg-amber-500 text-white flex items-center justify-center shadow-md">
            <Clock3 className="w-8 h-8" />
          </div>
          <h2 className="text-xl font-bold text-amber-950">Remedial Schedule Under Finalization</h2>
          <p className="text-amber-800 text-sm max-w-lg mx-auto leading-relaxed">
            {data.message}
          </p>
          {data.remedial_subjects && data.remedial_subjects.length > 0 && (
            <div className="pt-2">
              <span className="text-xs font-semibold text-amber-900 block mb-2">Pending Subjects:</span>
              <div className="flex flex-wrap justify-center gap-2">
                {data.remedial_subjects.map((s) => (
                  <span key={s} className="bg-amber-200/70 text-amber-950 text-xs font-bold px-3 py-1 rounded-lg">
                    {s}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Case 3: Published Schedules Available */}
      {data.status === 'SCHEDULED' && (
        <div className="space-y-4">
          <div className="flex items-center space-x-2 text-xs font-semibold text-slate-500">
            <Calendar className="w-4 h-4 text-brand-600" />
            <span>{data.message}</span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {data.schedules.map((session) => (
              <div
                key={session.id}
                className="bg-white rounded-2xl border-2 border-slate-200 hover:border-brand-500 p-6 shadow-sm transition space-y-4"
              >
                <div className="flex justify-between items-start border-b border-slate-100 pb-3">
                  <div>
                    <span className="text-xs font-mono font-bold text-brand-600 bg-brand-50 px-2 py-0.5 rounded">
                      {session.subject_code}
                    </span>
                    <h3 className="text-lg font-bold text-slate-900 mt-1">{session.subject_name}</h3>
                  </div>
                  <span className="bg-rose-100 text-rose-800 text-[11px] font-bold px-2.5 py-1 rounded-full">
                    Mandatory Session
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="bg-slate-50 p-3 rounded-xl space-y-1">
                    <span className="text-slate-400 font-medium flex items-center space-x-1">
                      <Calendar className="w-3.5 h-3.5 text-slate-500" />
                      <span>Date</span>
                    </span>
                    <span className="font-bold text-slate-800 text-sm block">{session.session_date}</span>
                  </div>

                  <div className="bg-slate-50 p-3 rounded-xl space-y-1">
                    <span className="text-slate-400 font-medium flex items-center space-x-1">
                      <Clock className="w-3.5 h-3.5 text-slate-500" />
                      <span>Time Slot</span>
                    </span>
                    <span className="font-bold text-slate-800 text-sm block">
                      {session.start_time} - {session.end_time}
                    </span>
                  </div>

                  <div className="bg-slate-50 p-3 rounded-xl space-y-1">
                    <span className="text-slate-400 font-medium flex items-center space-x-1">
                      <User className="w-3.5 h-3.5 text-slate-500" />
                      <span>Faculty In-Charge</span>
                    </span>
                    <span className="font-bold text-slate-800 text-xs block">{session.faculty_name}</span>
                  </div>

                  <div className="bg-slate-50 p-3 rounded-xl space-y-1">
                    <span className="text-slate-400 font-medium flex items-center space-x-1">
                      <MapPin className="w-3.5 h-3.5 text-slate-500" />
                      <span>Venue / Room</span>
                    </span>
                    <span className="font-bold text-brand-700 text-xs block">{session.classroom}</span>
                  </div>
                </div>

                {session.additional_instructions && (
                  <div className="bg-blue-50/50 border border-blue-100 p-3 rounded-xl text-xs text-slate-700 space-y-1">
                    <span className="font-semibold text-blue-900 flex items-center space-x-1">
                      <FileText className="w-3.5 h-3.5 text-blue-600" />
                      <span>Faculty Instructions:</span>
                    </span>
                    <p className="italic text-slate-600">{session.additional_instructions}</p>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
