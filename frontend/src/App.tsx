import React from 'react';
import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { Navbar } from './components/Navbar';
import { Sidebar } from './components/Sidebar';
import { Login } from './pages/Login';
import { TeacherDashboard } from './pages/teacher/TeacherDashboard';
import { UploadMarksheet } from './pages/teacher/UploadMarksheet';
import { RemedialLists } from './pages/teacher/RemedialLists';
import { CriteriaConfig } from './pages/teacher/CriteriaConfig';
import { TimetableManager } from './pages/teacher/TimetableManager';
import { StudentDashboard } from './pages/student/StudentDashboard';
import { StudentMarks } from './pages/student/StudentMarks';
import { StudentSchedule } from './pages/student/StudentSchedule';

const ProtectedLayout: React.FC<{ allowedRole?: 'TEACHER' | 'STUDENT'; children: React.ReactNode }> = ({
  allowedRole,
  children,
}) => {
  const { user, isAuthenticated, loading } = useAuth();
  const location = useLocation();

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

  if (allowedRole && user.role !== allowedRole) {
    return <Navigate to={user.role === 'TEACHER' ? '/teacher/dashboard' : '/student/dashboard'} replace />;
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
  return <Navigate to={user.role === 'TEACHER' ? '/teacher/dashboard' : '/student/dashboard'} replace />;
};

export const App: React.FC = () => {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/" element={<RootRedirect />} />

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
