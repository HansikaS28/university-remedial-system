import React from 'react';
import { useAuth } from '../context/AuthContext';
import { LogOut, GraduationCap, UserCircle } from 'lucide-react';

export const Navbar: React.FC = () => {
  const { user, logout } = useAuth();

  return (
    <header className="bg-white border-b border-slate-200 sticky top-0 z-30 shadow-sm">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex justify-between h-16">
          <div className="flex items-center space-x-3">
            <div className="bg-brand-900 text-white p-2 rounded-lg flex items-center justify-center shadow">
              <GraduationCap className="w-6 h-6 text-blue-200" />
            </div>
            <div>
              <span className="text-lg font-bold text-slate-900 tracking-tight">University Academic Portal</span>
              <span className="hidden sm:inline-block ml-2 text-xs font-medium text-slate-500 bg-slate-100 px-2 py-0.5 rounded">
                Remedial Class Management System
              </span>
            </div>
          </div>

          <div className="flex items-center space-x-4">
            {user && (
              <div className="flex items-center space-x-3 border-r border-slate-200 pr-4">
                <div className="text-right hidden sm:block">
                  <div className="text-sm font-semibold text-slate-800">{user.name || user.username}</div>
                  <div className="text-xs text-slate-500">
                    {user.role === 'STUDENT' ? `USN: ${user.usn || user.username}` : (user.department || 'Faculty')}
                  </div>
                </div>
                <div className="w-9 h-9 rounded-full bg-brand-100 text-brand-800 flex items-center justify-center font-bold text-sm">
                  {user.role === 'STUDENT' ? 'ST' : 'PR'}
                </div>
                <span className={`text-xs px-2.5 py-0.5 rounded-full font-semibold ${
                  user.role === 'STUDENT'
                    ? 'bg-emerald-100 text-emerald-800'
                    : user.is_admin || user.role === 'ADMIN'
                    ? 'bg-purple-100 text-purple-800'
                    : 'bg-indigo-100 text-indigo-800'
                }`}>
                  {user.is_admin && user.role === 'TEACHER' ? 'ADMIN / TEACHER' : user.role}
                </span>
              </div>
            )}

            <button
              onClick={logout}
              className="inline-flex items-center space-x-1 px-3 py-1.5 border border-slate-300 rounded-md text-sm font-medium text-slate-700 bg-white hover:bg-slate-50 transition"
              title="Logout"
            >
              <LogOut className="w-4 h-4 text-slate-500" />
              <span className="hidden sm:inline">Logout</span>
            </button>
          </div>
        </div>
      </div>
    </header>
  );
};
