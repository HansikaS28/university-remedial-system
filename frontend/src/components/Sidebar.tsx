import React from 'react';
import { NavLink } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import {
  LayoutDashboard,
  UploadCloud,
  Sliders,
  Users,
  Calendar,
  BookOpen,
  Award,
  CheckCircle2,
  KeyRound,
  UserCheck,
  Eye,
  ClipboardList,
  CalendarClock
} from 'lucide-react';

export const Sidebar: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = Boolean(user?.is_admin || user?.role === 'ADMIN');
  const isTeacher = user?.role === 'TEACHER';
  const mustChangePassword = Boolean(user?.must_change_password);

  const teacherNav = [
    { name: 'Dashboard', path: '/teacher/dashboard', icon: LayoutDashboard },
    { name: 'Upload Marksheet', path: '/teacher/upload', icon: UploadCloud },
    { name: 'Eligibility Criteria', path: '/teacher/criteria', icon: Sliders },
    { name: 'Remedial Lists', path: '/teacher/remedials', icon: Users },
    { name: 'Timetable Manager', path: '/teacher/timetable', icon: Calendar },
  ];

  const adminNav = [
    { name: 'Teacher Approvals', path: '/admin/teacher-approvals', icon: UserCheck },
    { name: 'Teacher Monitoring', path: '/admin/teachers', icon: Eye },
    { name: 'University Remedial List', path: '/admin/remedial-list', icon: ClipboardList },
    { name: 'Centralized Timetable', path: '/admin/timetable', icon: CalendarClock },
  ];

  const studentNav = [
    { name: 'My Dashboard', path: '/student/dashboard', icon: LayoutDashboard },
    { name: 'Marks & Eligibility', path: '/student/marks', icon: BookOpen },
    { name: 'Remedial Schedule', path: '/student/schedule', icon: Calendar },
  ];

  const navItems = mustChangePassword
    ? [{ name: 'Change Password', path: '/change-password', icon: KeyRound }]
    : [
      ...(isTeacher ? teacherNav : isAdmin ? [] : studentNav),
      ...(isAdmin ? adminNav : []),
      { name: 'Change Password', path: '/change-password', icon: KeyRound },
    ];

  return (
    <aside className="w-64 bg-slate-900 text-slate-300 flex-shrink-0 min-h-[calc(100vh-4rem)] flex flex-col justify-between">
      <div className="p-4 space-y-6">
        <div>
          <div className="px-3 text-xs font-semibold uppercase tracking-wider text-slate-400 mb-3">
            {isTeacher ? 'Teacher Controls' : 'Student Space'}
          </div>
          <nav className="space-y-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.path}
                  to={item.path}
                  className={({ isActive }) =>
                    `flex items-center space-x-3 px-3 py-2.5 rounded-lg text-sm font-medium transition ${isActive
                      ? 'bg-brand-600 text-white shadow-sm'
                      : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                    }`
                  }
                >
                  <Icon className="w-5 h-5 flex-shrink-0" />
                  <span>{item.name}</span>
                </NavLink>
              );
            })}
          </nav>
        </div>

        {/* Quick status box */}
        <div className="bg-slate-800/70 border border-slate-700/60 rounded-xl p-3 text-xs space-y-2">
          <div className="flex items-center space-x-1.5 text-blue-400 font-semibold">
            <CheckCircle2 className="w-4 h-4" />
            <span>Academic Cycle 2026</span>
          </div>
          <p className="text-slate-400 leading-relaxed">
            {isTeacher
              ? 'Automated marks analysis and timetable publishing active for Semester 5.'
              : 'Keep track of scheduled remedial intervention classes and eligibility status.'}
          </p>
        </div>
      </div>

      <div className="p-4 border-t border-slate-800 text-xs text-slate-500 text-center">
        University Remedial System v1.0
      </div>
    </aside>
  );
};
