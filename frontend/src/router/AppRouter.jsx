/**
 * Application router — role-based routing for Student, TPO, Admin, Faculty, and Recruiter portals.
 * Uses React.lazy + Suspense for route-level code splitting.
 */

import { lazy, Suspense } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { PageLoader } from '../components/ui/StateViews';

// Auth pages (keep LoginPage fast & lazy-split secondary auth pages)
const LoginPage = lazy(() => import('../pages/auth/LoginPage'));
const RegisterPage = lazy(() => import('../pages/auth/RegisterPage'));
const ResetPasswordPage = lazy(() => import('../pages/auth/ResetPasswordPage'));

// Layouts
const AdminLayout = lazy(() => import('../layouts/AdminLayout'));
const StudentLayout = lazy(() => import('../layouts/StudentLayout'));
const TPOLayout = lazy(() => import('../layouts/TPOLayout'));
const FacultyLayout = lazy(() =>
  import('../pages/faculty/FacultyDashboard').then((m) => ({ default: m.FacultyLayout }))
);
const RecruiterLayout = lazy(() =>
  import('../pages/recruiter/RecruiterDashboard').then((m) => ({ default: m.RecruiterLayout }))
);

// Admin portal
const AdminDashboard = lazy(() => import('../pages/admin/AdminDashboard'));
const DataMigration = lazy(() => import('../pages/admin/DataMigration'));
const UserManagement = lazy(() => import('../pages/admin/UserManagement'));
const SystemSettings = lazy(() => import('../pages/admin/SystemSettings'));

// Faculty & Recruiter portals
const FacultyDashboard = lazy(() => import('../pages/faculty/FacultyDashboard'));
const RecruiterDashboard = lazy(() => import('../pages/recruiter/RecruiterDashboard'));

// Student portal
const StudentDashboard = lazy(() => import('../pages/student/Dashboard'));
const StudentProfile = lazy(() => import('../pages/student/Profile'));
const JobMatches = lazy(() => import('../pages/student/JobMatches'));
const SkillGap = lazy(() => import('../pages/student/SkillGap'));
const Roadmap = lazy(() => import('../pages/student/Roadmap'));
const Notifications = lazy(() => import('../pages/student/Notifications'));
const PlacementDrives = lazy(() => import('../pages/student/PlacementDrives'));
const DriveDetail = lazy(() => import('../pages/student/DriveDetail'));
const InterviewExperiences = lazy(() => import('../pages/student/InterviewExperiences'));
const AssessmentsList = lazy(() => import('../pages/student/AssessmentsList'));
const AssessmentTake = lazy(() => import('../pages/student/AssessmentTake'));
const PublicPortfolio = lazy(() => import('../pages/student/PublicPortfolio'));
const QuizCenter = lazy(() => import('../pages/student/QuizCenter'));
const SkillTrends = lazy(() => import('../pages/student/SkillTrends'));
const Benchmark = lazy(() => import('../pages/student/Benchmark'));
const AssessmentAnalytics = lazy(() => import('../pages/student/AssessmentAnalytics'));
const AlumniMentorship = lazy(() => import('../pages/student/AlumniMentorship'));
const PrepHub = lazy(() => import('../pages/student/PrepHub'));
const CompanyReviews = lazy(() => import('../pages/student/CompanyReviews'));
const ApplicationTracker = lazy(() => import('../pages/student/ApplicationTracker'));
const DocumentVault = lazy(() => import('../pages/student/DocumentVault'));
const MyExamResults = lazy(() => import('../pages/student/MyExamResults'));

// TPO portal
const TPODashboard = lazy(() => import('../pages/tpo/Dashboard'));
const TPOStudents = lazy(() => import('../pages/tpo/Students'));
const TPODrives = lazy(() => import('../pages/tpo/Drives'));
const TPOAnalytics = lazy(() => import('../pages/tpo/Analytics'));
const DriveCalendar = lazy(() => import('../pages/tpo/DriveCalendar'));
const OfferPipeline = lazy(() => import('../pages/tpo/OfferPipeline'));
const ExamUploads = lazy(() => import('../pages/tpo/ExamUploads'));

// Shared
const NotFound = lazy(() => import('../pages/NotFound'));

function _homeForRole(role) {
  const map = {
    admin: '/admin/dashboard',
    student: '/student/dashboard',
    tpo: '/tpo/dashboard',
    faculty: '/faculty/dashboard',
    hod: '/faculty/dashboard',
    recruiter: '/recruiter/dashboard',
  };
  return map[role] || '/login';
}

function ProtectedRoute({ children, roles }) {
  const { user, loading } = useAuth();

  if (loading) {
    return <PageLoader label="Verifying session..." />;
  }

  if (!user) return <Navigate to="/login" replace />;
  if (roles && !roles.includes(user.role)) return <Navigate to={_homeForRole(user.role)} replace />;

  return children;
}

export function AppRouter() {
  const { user } = useAuth();

  return (
    <BrowserRouter>
      <Suspense fallback={<PageLoader label="Loading portal module..." />}>
        <Routes>
          {/* Public */}
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route path="/portfolio/slug/:slug" element={<PublicPortfolio />} />
          <Route path="/portfolio/:studentId" element={<PublicPortfolio />} />
          <Route path="/student/portfolio/:studentId" element={<PublicPortfolio />} />

          {/* Root redirect based on role */}
          <Route
            path="/"
            element={
              user
                ? <Navigate to={_homeForRole(user.role)} replace />
                : <Navigate to="/login" replace />
            }
          />

          {/* ─── Admin Portal ─── */}
          <Route
            path="/admin"
            element={
              <ProtectedRoute roles={['admin']}>
                <AdminLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="dashboard" replace />} />
            <Route path="dashboard" element={<AdminDashboard />} />
            <Route path="migration" element={<DataMigration />} />
            <Route path="users" element={<UserManagement />} />
            <Route path="settings" element={<SystemSettings />} />
            <Route path="notifications" element={<Notifications />} />
          </Route>

          {/* ─── Student Portal ─── */}
          <Route
            path="/student"
            element={
              <ProtectedRoute roles={['student']}>
                <StudentLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="dashboard" replace />} />
            <Route path="dashboard" element={<StudentDashboard />} />
            <Route path="profile" element={<StudentProfile />} />
            <Route path="matches" element={<JobMatches />} />
            <Route path="skill-gap" element={<SkillGap />} />
            <Route path="roadmap" element={<Roadmap />} />
            <Route path="notifications" element={<Notifications />} />
            <Route path="drives" element={<PlacementDrives />} />
            <Route path="drives/:id" element={<DriveDetail />} />
            <Route path="experiences" element={<InterviewExperiences />} />
            <Route path="assessments" element={<AssessmentsList />} />
            <Route path="assessments/:id/take" element={<AssessmentTake />} />
            <Route path="assessments/analytics" element={<AssessmentAnalytics />} />
            <Route path="skill-trends" element={<SkillTrends />} />
            <Route path="benchmark" element={<Benchmark />} />
            <Route path="quiz" element={<QuizCenter />} />
            <Route path="mentorship" element={<AlumniMentorship />} />
            <Route path="prep" element={<PrepHub />} />
            <Route path="company-insights" element={<CompanyReviews />} />
            <Route path="applications" element={<ApplicationTracker />} />
            <Route path="vault" element={<DocumentVault />} />
            <Route path="exam-results" element={<MyExamResults />} />
          </Route>

          {/* ─── TPO Portal ─── */}
          <Route
            path="/tpo"
            element={
              <ProtectedRoute roles={['tpo', 'admin']}>
                <TPOLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="dashboard" replace />} />
            <Route path="dashboard" element={<TPODashboard />} />
            <Route path="students" element={<TPOStudents />} />
            <Route path="drives" element={<TPODrives />} />
            <Route path="drives/:id" element={<DriveDetail />} />
            <Route path="calendar" element={<DriveCalendar />} />
            <Route path="offers" element={<OfferPipeline />} />
            <Route path="analytics" element={<TPOAnalytics />} />
            <Route path="exam-uploads" element={<ExamUploads />} />
            <Route path="notifications" element={<Notifications />} />
          </Route>

          {/* ─── Faculty / HOD Portal ─── */}
          <Route
            path="/faculty"
            element={
              <ProtectedRoute roles={['faculty', 'hod', 'admin']}>
                <FacultyLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="dashboard" replace />} />
            <Route path="dashboard" element={<FacultyDashboard />} />
            <Route path="notifications" element={<Notifications />} />
          </Route>

          {/* ─── Recruiter Portal ─── */}
          <Route
            path="/recruiter"
            element={
              <ProtectedRoute roles={['recruiter', 'tpo', 'admin']}>
                <RecruiterLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="dashboard" replace />} />
            <Route path="dashboard" element={<RecruiterDashboard />} />
            <Route path="notifications" element={<Notifications />} />
          </Route>

          <Route path="*" element={<NotFound />} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  );
}
