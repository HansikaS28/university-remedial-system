import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { api } from '../api/client';
import {
  GraduationCap,
  ShieldCheck,
  UserCheck,
  AlertCircle,
  ArrowRight,
  Eye,
  EyeOff,
  UserPlus,
} from 'lucide-react';

export const Login: React.FC<{ initialRole?: 'TEACHER' | 'STUDENT' }> = ({ initialRole }) => {
  const [role, setRole] = useState<'TEACHER' | 'STUDENT'>(initialRole || 'TEACHER');
  const [username, setUsername] = useState(initialRole === 'STUDENT' ? '' : '');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const { login } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    if (initialRole) {
      setRole(initialRole);
      setError(null);
    }
  }, [initialRole]);

  const handleRoleSwitch = (newRole: 'TEACHER' | 'STUDENT') => {
    setRole(newRole);
    setError(null);
    setUsername('');
    setPassword('');
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);

    try {
      const res = await api.post('/auth/login', {
        username: username.trim(),
        password: password
      });

      const data = res.data;
      if (role === 'STUDENT' && data.role !== 'STUDENT') {
        setError('This is a Teacher/Admin account. Switch to Teacher Sign In to continue.');
        setLoading(false);
        return;
      }
      if (role === 'TEACHER' && data.role === 'STUDENT') {
        setError('This is a Student account. Switch to Student Sign In to continue.');
        setLoading(false);
        return;
      }

      const mustChange = Boolean(data.must_change_password);
      const isAdmin = Boolean(data.is_admin || data.role === 'ADMIN');
      login(data.access_token, data.role, data.username, data.name, mustChange, isAdmin);

      if (mustChange) {
        navigate('/change-password');
      } else if (data.role === 'ADMIN') {
        navigate('/admin/teacher-approvals');
      } else if (data.role === 'TEACHER') {
        navigate('/teacher/dashboard');
      } else {
        navigate('/student/dashboard');
      }
    } catch (err: any) {
      const msg = err.response?.data?.detail || 'Authentication failed. Please verify credentials.';
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  const fillQuickAccount = (u: string, p: string, r: 'TEACHER' | 'STUDENT') => {
    setRole(r);
    setUsername(u);
    setPassword(p);
    setError(null);
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-slate-800 to-brand-950 flex flex-col justify-center py-12 sm:px-6 lg:px-8">
      <div className="sm:mx-auto sm:w-full sm:max-w-md text-center">
        <div className="inline-flex p-3 rounded-2xl bg-brand-600/20 text-brand-400 border border-brand-500/30 mb-4 shadow-lg shadow-brand-900/40">
          <GraduationCap className="w-10 h-10" />
        </div>
        <h2 className="text-3xl font-extrabold text-white tracking-tight">University Academic Portal</h2>
        <p className="mt-2 text-sm text-slate-300">
          Automated Student Performance Analysis & Remedial Class Management
        </p>
      </div>

      <div className="mt-8 sm:mx-auto sm:w-full sm:max-w-md px-4 sm:px-0">
        <div className="bg-white py-8 px-6 shadow-2xl rounded-2xl sm:px-10 border border-slate-100">
          {/* Role selector tabs */}
          <div className="flex rounded-lg bg-slate-100 p-1 mb-4">
            <button
              type="button"
              onClick={() => handleRoleSwitch('TEACHER')}
              className={`flex-1 py-2 text-xs font-semibold rounded-md transition flex items-center justify-center space-x-1.5 ${
                role === 'TEACHER'
                  ? 'bg-white text-brand-900 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <ShieldCheck className="w-4 h-4 text-brand-600" />
              <span>Teacher / Admin</span>
            </button>
            <button
              type="button"
              onClick={() => handleRoleSwitch('STUDENT')}
              className={`flex-1 py-2 text-xs font-semibold rounded-md transition flex items-center justify-center space-x-1.5 ${
                role === 'STUDENT'
                  ? 'bg-white text-emerald-900 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <UserCheck className="w-4 h-4 text-emerald-600" />
              <span>Student</span>
            </button>
          </div>

          {/* Sign In vs Sign Up sub-navigation */}
          <div className="grid grid-cols-2 gap-2 mb-6 text-xs">
            <span
              className={`py-2 px-3 rounded-lg text-center font-semibold border ${
                role === 'STUDENT'
                  ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                  : 'bg-brand-50 text-brand-800 border-brand-200'
              }`}
            >
              {role === 'STUDENT' ? 'Student Sign In' : 'Teacher Sign In'}
            </span>
            <Link
              to={role === 'STUDENT' ? '/register/student' : '/register/teacher'}
              className="py-2 px-3 rounded-lg text-center font-semibold border border-slate-200 text-slate-600 hover:bg-slate-50 hover:text-slate-900 transition inline-flex items-center justify-center space-x-1"
            >
              <UserPlus className="w-3.5 h-3.5" />
              <span>{role === 'STUDENT' ? 'Student Sign Up' : 'Teacher Sign Up'}</span>
            </Link>
          </div>

          {error && (
            <div className="mb-4 bg-red-50 border border-red-200 text-red-700 px-3.5 py-2.5 rounded-lg text-xs flex items-center space-x-2">
              <AlertCircle className="w-4 h-4 flex-shrink-0 text-red-600" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-700 mb-1">
                {role === 'STUDENT' ? 'Student USN or Registered Email' : 'Email, Employee ID, or Username'}
              </label>
              <input
                type="text"
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder={role === 'STUDENT' ? 'e.g. 1AB23CS001 or student@university.edu' : 'e.g. faculty@university.edu'}
                className="w-full px-3.5 py-2.5 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-brand-500 focus:border-brand-500"
              />
              {role === 'STUDENT' && (
                <p className="mt-1 text-xs text-slate-400">
                  Sign in with your USN or registered email and your password (or temporary password on first login).
                </p>
              )}
            </div>

            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-700">
                  Password
                </label>
                <Link
                  to="/forgot-password"
                  className="text-xs font-semibold text-brand-600 hover:text-brand-800"
                >
                  Forgot password?
                </Link>
              </div>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full px-3.5 py-2.5 pr-10 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-brand-500 focus:border-brand-500"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="absolute inset-y-0 right-2.5 flex items-center text-slate-500 hover:text-slate-700"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className={`w-full py-2.5 px-4 rounded-lg text-sm font-semibold text-white shadow-md transition flex items-center justify-center space-x-2 ${
                loading ? 'opacity-70 cursor-not-allowed' : ''
              } ${role === 'TEACHER' ? 'bg-brand-600 hover:bg-brand-700' : 'bg-emerald-600 hover:bg-emerald-700'}`}
            >
              <span>{loading ? 'Authenticating...' : `Sign in as ${role === 'TEACHER' ? 'Teacher' : 'Student'}`}</span>
              {!loading && <ArrowRight className="w-4 h-4" />}
            </button>
          </form>

          {/* Quick Demo Accounts (Development Only) */}
          {import.meta.env.DEV && (
            <div className="mt-6 pt-5 border-t border-slate-100">
              <div className="text-xs font-medium text-slate-400 mb-2">Quick Demo Accounts:</div>
              <div className="grid grid-cols-1 gap-1.5 text-xs">
                <button
                  type="button"
                  onClick={() => fillQuickAccount('teacher', 'teacher@123', 'TEACHER')}
                  className="text-left px-2.5 py-1.5 bg-slate-50 hover:bg-slate-100 rounded border border-slate-200 text-slate-700 flex justify-between items-center transition"
                >
                  <span><b>Teacher / Admin:</b> teacher / teacher@123</span>
                  <span className="text-[10px] bg-indigo-50 text-indigo-700 px-1.5 py-0.5 rounded font-medium">Admin</span>
                </button>
                <button
                  type="button"
                  onClick={() => fillQuickAccount('1AB23CS001', '1ab23cs001@123', 'STUDENT')}
                  className="text-left px-2.5 py-1.5 bg-slate-50 hover:bg-slate-100 rounded border border-slate-200 text-slate-700 flex justify-between items-center transition"
                >
                  <span><b>Student (1AB23CS001)</b></span>
                  <span className="text-[10px] bg-red-50 text-red-700 px-1.5 py-0.5 rounded font-medium">Has Remedial</span>
                </button>
                <button
                  type="button"
                  onClick={() => fillQuickAccount('1AB23CS002', '1ab23cs002@123', 'STUDENT')}
                  className="text-left px-2.5 py-1.5 bg-slate-50 hover:bg-slate-100 rounded border border-slate-200 text-slate-700 flex justify-between items-center transition"
                >
                  <span><b>Student (1AB23CS002)</b></span>
                  <span className="text-[10px] bg-emerald-50 text-emerald-700 px-1.5 py-0.5 rounded font-medium">All Eligible</span>
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
