import React from 'react';
import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { Navbar } from './components/Navbar';
import { Sidebar } from './components/Sidebar';
import { Login } from './pages/Login';
import { ChangePassword } from './pages/ChangePassword';
import { StudentRegister } from './pages/StudentRegister';
import { TeacherRegister } from './pages/TeacherRegister';
import { ForgotPassword } from './pages/ForgotPassword';
import { TeacherApprovals } from './pages/admin/TeacherApprovals';
import { AdminTeacherMonitoring } from './pages/admin/AdminTeacherMonitoring';
import { AdminTeacherDetail } from './pages/admin/AdminTeacherDetail';
import { ConsolidatedRemedialList } from './pages/admin/ConsolidatedRemedialList';
import { AdminTimetable } from './pages/admin/AdminTimetable';
import { TeacherDashboard } from './pages/teacher/TeacherDashboard';
import { UploadMarksheet } from './pages/teacher/UploadMarksheet';
import { RemedialLists } from './pages/teacher/RemedialLists';
import { CriteriaConfig } from './pages/teacher/CriteriaConfig';
import { TimetableManager } from './pages/teacher/TimetableManager';
import { StudentDashboard } from './pages/student/StudentDashboard';
import { StudentMarks } from './pages/student/StudentMarks';
import { StudentSchedule } from './pages/student/StudentSchedule';

const ProtectedLayout: React.FC<{
  allowedRole?: 'TEACHER' | 'STUDENT' | 'ADMIN';
  requireAdmin?: boolean;
  allowMustChangePassword?: boolean;
  children: React.ReactNode;
}> = ({
  allowedRole,
  requireAdmin = false,
  allowMustChangePassword = false,
  children,
}) => {
    const { user, isAuthenticated, loading } = useAuth();
    const location = useLocation();
    const isAdmin = Boolean(user?.is_admin || user?.role === 'ADMIN');

    if (loading) {
      return (
        <div className="min-h-screen flex items-center justify-center bg-slate-50">
          <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-brand-600"></div>
        </div>
      );
    }

    if (!isAuthenticated || !user) {
      return <Navigate to="/login" state={{ from: location }} replace />;
    }

    if (user.must_change_password && !allowMustChangePassword) {
      return <Navigate to="/change-password" replace />;
    }

    if (requireAdmin && !isAdmin) {
      return (
        <Navigate
          to={user.role === 'TEACHER' ? '/teacher/dashboard' : '/student/dashboard'}
          replace
        />
      );
    }

    if (allowedRole && user.role !== allowedRole) {
      const fallback =
        user.role === 'ADMIN'
          ? '/admin/teacher-approvals'
          : user.role === 'TEACHER'
            ? '/teacher/dashboard'
            : '/student/dashboard';
      return <Navigate to={fallback} replace />;
    }

    return (
      <div className="min-h-screen flex flex-col bg-slate-50">
        <Navbar />
        <div className="flex-1 flex">
          <Sidebar />
          <main className="flex-1 p-6 lg:p-8 max-w-7xl w-full mx-auto overflow-y-auto">
            {children}
          </main>
        </div>
      </div>
    );
  };

const RootRedirect: React.FC = () => {
  const { user, isAuthenticated, loading } = useAuth();

  if (loading) return null;
  if (!isAuthenticated || !user) return <Navigate to="/login" replace />;
  if (user.must_change_password) return <Navigate to="/change-password" replace />;
  if (user.role === 'ADMIN') return <Navigate to="/admin/teacher-approvals" replace />;
  return <Navigate to={user.role === 'TEACHER' ? '/teacher/dashboard' : '/student/dashboard'} replace />;
};

export const App: React.FC = () => {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/login/student" element={<Login initialRole="STUDENT" />} />
          <Route path="/login/teacher" element={<Login initialRole="TEACHER" />} />
          <Route path="/register/student" element={<StudentRegister />} />
          <Route path="/register/teacher" element={<TeacherRegister />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/reset-password" element={<ForgotPassword />} />
          <Route path="/" element={<RootRedirect />} />
          <Route
            path="/admin/teacher-approvals"
            element={
              <ProtectedLayout requireAdmin>
                <TeacherApprovals />
              </ProtectedLayout>
            }
          />
          <Route
            path="/admin/teachers"
            element={
              <ProtectedLayout requireAdmin>
                <AdminTeacherMonitoring />
              </ProtectedLayout>
            }
          />
          <Route
            path="/admin/teachers/:teacherId"
            element={
              <ProtectedLayout requireAdmin>
                <AdminTeacherDetail />
              </ProtectedLayout>
            }
          />
          <Route
            path="/admin/remedial-list"
            element={
              <ProtectedLayout requireAdmin>
                <ConsolidatedRemedialList />
              </ProtectedLayout>
            }
          />
          <Route
            path="/admin/timetable"
            element={
              <ProtectedLayout requireAdmin>
                <AdminTimetable />
              </ProtectedLayout>
            }
          />
          <Route
            path="/change-password"
            element={
              <ProtectedLayout allowMustChangePassword>
                <ChangePassword />
              </ProtectedLayout>
            }
          />

          {/* Teacher Routes */}
          <Route
            path="/teacher/dashboard"
            element={
              <ProtectedLayout allowedRole="TEACHER">
                <TeacherDashboard />
              </ProtectedLayout>
            }
          />
          <Route
            path="/teacher/upload"
            element={
              <ProtectedLayout allowedRole="TEACHER">
                <UploadMarksheet />
              </ProtectedLayout>
            }
          />
          <Route
            path="/teacher/remedials"
            element={
              <ProtectedLayout allowedRole="TEACHER">
                <RemedialLists />
              </ProtectedLayout>
            }
          />
          <Route
            path="/teacher/criteria"
            element={
              <ProtectedLayout allowedRole="TEACHER">
                <CriteriaConfig />
              </ProtectedLayout>
            }
          />
          <Route
            path="/teacher/timetable"
            element={
              <ProtectedLayout allowedRole="TEACHER">
                <TimetableManager />
              </ProtectedLayout>
            }
          />

          {/* Student Routes */}
          <Route
            path="/student/dashboard"
            element={
              <ProtectedLayout allowedRole="STUDENT">
                <StudentDashboard />
              </ProtectedLayout>
            }
          />
          <Route
            path="/student/marks"
            element={
              <ProtectedLayout allowedRole="STUDENT">
                <StudentMarks />
              </ProtectedLayout>
            }
          />
          <Route
            path="/student/schedule"
            element={
              <ProtectedLayout allowedRole="STUDENT">
                <StudentSchedule />
              </ProtectedLayout>
            }
          />

          {/* Catch-all redirect */}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
};

export default App;
