import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import { validatePasswordStrength } from '../utils/passwordValidation';
import {
  GraduationCap,
  UserCheck,
  AlertCircle,
  CheckCircle2,
  Eye,
  EyeOff,
  ArrowRight,
  KeyRound,
  Info,
} from 'lucide-react';

export const StudentRegister: React.FC = () => {
  const navigate = useNavigate();

  const [name, setName] = useState('');
  const [usn, setUsn] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [activationMode, setActivationMode] = useState(false);
  const [temporaryPassword, setTemporaryPassword] = useState('');

  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [showTempPassword, setShowTempPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);

    if (!name.trim() || !usn.trim() || !email.trim()) {
      setError('Please fill in your full name, USN, and email address.');
      return;
    }

    const pwdError = validatePasswordStrength(password, confirmPassword);
    if (pwdError) {
      setError(pwdError);
      return;
    }

    if (activationMode && !temporaryPassword) {
      setError('Please enter the one-time temporary password issued by your teacher.');
      return;
    }

    setLoading(true);
    try {
      const endpoint = activationMode ? '/auth/activate-student' : '/auth/register/student';
      const payload: Record<string, string> = {
        name: name.trim(),
        usn: usn.trim().toUpperCase(),
        email: email.trim().toLowerCase(),
        password,
        confirm_password: confirmPassword,
      };
      if (activationMode || temporaryPassword) {
        payload.temporary_password = temporaryPassword;
      }

      const res = await api.post(endpoint, payload);
      setSuccess(
        res.data.message ||
          'Student account ready! Redirecting to Student Sign In...'
      );
      setTimeout(() => {
        navigate('/login/student');
      }, 1600);
    } catch (err: any) {
      const respData = err.response?.data;
      if (respData?.code === 'ACTIVATION_REQUIRED') {
        setActivationMode(true);
        setError(respData.detail);
      } else {
        setError(respData?.detail || 'Student registration failed. Please check your details.');
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-slate-800 to-brand-950 flex flex-col justify-center py-12 sm:px-6 lg:px-8">
      <div className="sm:mx-auto sm:w-full sm:max-w-md text-center">
        <div className="inline-flex p-3 rounded-2xl bg-emerald-600/20 text-emerald-400 border border-emerald-500/30 mb-4 shadow-lg shadow-emerald-950/40">
          <GraduationCap className="w-10 h-10" />
        </div>
        <h2 className="text-3xl font-extrabold text-white tracking-tight">Student Registration</h2>
        <p className="mt-2 text-sm text-slate-300">
          Verify your university USN and create your Student Portal account
        </p>
      </div>

      <div className="mt-8 sm:mx-auto sm:w-full sm:max-w-md px-4 sm:px-0">
        <div className="bg-white py-8 px-6 shadow-2xl rounded-2xl sm:px-10 border border-slate-100">
          <div className="flex rounded-lg bg-slate-100 p-1 mb-6">
            <Link
              to="/login/student"
              className="flex-1 py-2 text-xs font-semibold rounded-md text-slate-600 hover:text-slate-900 text-center transition"
            >
              Student Sign In
            </Link>
            <span className="flex-1 py-2 text-xs font-semibold rounded-md bg-white text-emerald-900 shadow-sm text-center flex items-center justify-center space-x-1.5">
              <UserCheck className="w-4 h-4 text-emerald-600" />
              <span>Student Sign Up</span>
            </span>
          </div>

          <div className="mb-4 bg-slate-50 border border-slate-200 rounded-lg px-3.5 py-2.5 text-xs text-slate-600 flex items-start space-x-2">
            <Info className="w-4 h-4 text-brand-600 flex-shrink-0 mt-0.5" />
            <span>
              Your USN and full name must match an uploaded marksheet record. If your teacher gave you a temporary password, toggle account activation below.
            </span>
          </div>

          {error && (
            <div className="mb-4 bg-red-50 border border-red-200 text-red-700 px-3.5 py-2.5 rounded-lg text-xs flex items-start space-x-2">
              <AlertCircle className="w-4 h-4 flex-shrink-0 text-red-600 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {success && (
            <div className="mb-4 bg-emerald-50 border border-emerald-200 text-emerald-800 px-3.5 py-2.5 rounded-lg text-xs flex items-start space-x-2">
              <CheckCircle2 className="w-4 h-4 flex-shrink-0 text-emerald-600 mt-0.5" />
              <span>{success}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-700 mb-1">
                Full Name
              </label>
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="As listed on your marksheet"
                className="w-full px-3.5 py-2.5 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-700 mb-1">
                University Seat Number (USN)
              </label>
              <input
                type="text"
                required
                value={usn}
                onChange={(e) => setUsn(e.target.value)}
                placeholder="e.g. 1AB23CS010"
                className="w-full px-3.5 py-2.5 border border-slate-300 rounded-lg text-sm font-mono uppercase focus:outline-none focus:ring-2 focus:ring-emerald-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-700 mb-1">
                Email Address
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="student@university.edu"
                className="w-full px-3.5 py-2.5 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
              />
            </div>

            <div className="pt-1">
              <label className="inline-flex items-center space-x-2 text-xs font-medium text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={activationMode}
                  onChange={(e) => setActivationMode(e.target.checked)}
                  className="rounded border-slate-300 text-emerald-600 focus:ring-emerald-500"
                />
                <span>I received a one-time temporary password from my teacher</span>
              </label>
            </div>

            {activationMode && (
              <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl space-y-2">
                <div className="flex items-center space-x-1.5 text-xs font-semibold text-amber-900">
                  <KeyRound className="w-4 h-4 text-amber-700" />
                  <span>First-Time Account Activation</span>
                </div>
                <div className="relative">
                  <input
                    type={showTempPassword ? 'text' : 'password'}
                    required={activationMode}
                    value={temporaryPassword}
                    onChange={(e) => setTemporaryPassword(e.target.value)}
                    placeholder="Enter temporary password"
                    className="w-full px-3.5 py-2 pr-10 border border-amber-300 bg-white rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-amber-500"
                  />
                  <button
                    type="button"
                    onClick={() => setShowTempPassword((v) => !v)}
                    aria-label={showTempPassword ? 'Hide temporary password' : 'Show temporary password'}
                    className="absolute inset-y-0 right-2.5 flex items-center text-slate-500 hover:text-slate-700"
                  >
                    {showTempPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-700 mb-1">
                Password
              </label>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Min 8 chars (letters & numbers)"
                  className="w-full px-3.5 py-2.5 pr-10 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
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

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-700 mb-1">
                Confirm Password
              </label>
              <div className="relative">
                <input
                  type={showConfirm ? 'text' : 'password'}
                  required
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Re-enter password"
                  className="w-full px-3.5 py-2.5 pr-10 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
                />
                <button
                  type="button"
                  onClick={() => setShowConfirm((v) => !v)}
                  aria-label={showConfirm ? 'Hide confirm password' : 'Show confirm password'}
                  className="absolute inset-y-0 right-2.5 flex items-center text-slate-500 hover:text-slate-700"
                >
                  {showConfirm ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full py-2.5 px-4 rounded-lg text-sm font-semibold text-white bg-emerald-600 hover:bg-emerald-700 shadow-md transition flex items-center justify-center space-x-2 disabled:opacity-60"
            >
              <span>
                {loading
                  ? 'Verifying & Creating Account...'
                  : activationMode
                  ? 'Activate Student Account'
                  : 'Complete Student Sign Up'}
              </span>
              {!loading && <ArrowRight className="w-4 h-4" />}
            </button>
          </form>

          <div className="mt-5 pt-4 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
            <Link to="/login/teacher" className="text-brand-600 hover:text-brand-800 font-medium">
              Faculty Portal &rarr;
            </Link>
            <Link to="/forgot-password" className="text-slate-500 hover:text-slate-800 font-medium">
              Forgot Password?
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
};
