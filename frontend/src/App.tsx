import { lazy, Suspense } from "react";
import { Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { AdminLayout, EmployeeLayout, FacultyLayout, StudentLayout } from "./components/layout/Layouts";
import { PageSkeleton } from "./components/ui";
import { homeFor, useAuth } from "./lib/auth";
import type { Role } from "./lib/types";
import { ChangePassword, ForgotPassword, Login, ResetPassword } from "./pages/Auth";

const AdminDashboard = lazy(() => import("./pages/admin/Dashboard"));
const People = lazy(() => import("./pages/admin/People"));
const Departments = lazy(() => import("./pages/admin/Departments"));
const Enrollment = lazy(() => import("./pages/admin/Enrollment"));
const AttendanceAdmin = lazy(() => import("./pages/admin/Attendance"));
const LocationPage = lazy(() => import("./pages/admin/Location"));
const Reports = lazy(() => import("./pages/admin/Reports"));
const Users = lazy(() => import("./pages/admin/Users"));
const AuditLogs = lazy(() => import("./pages/admin/AuditLogs"));
const SettingsPage = lazy(() => import("./pages/admin/Settings"));
const PortalDashboard = lazy(() => import("./pages/portal/Dashboard"));
const MarkAttendance = lazy(() => import("./pages/portal/MarkAttendance"));
const HistoryPage = lazy(() => import("./pages/portal/History"));
const CalendarPage = lazy(() => import("./pages/portal/Calendar"));
const Profile = lazy(() => import("./pages/portal/Profile"));
const LeavePage = lazy(() => import("./pages/portal/Leave"));
const LeaveRequests = lazy(() => import("./pages/admin/Leaves"));
const LiveLocation = lazy(() => import("./pages/admin/Live"));
const OutsideCampus = lazy(() => import("./pages/Outside"));
const Landing = lazy(() => import("./pages/Landing"));

/** UX only: every endpoint enforces the same rules on the server. */
export function RequireRole({ roles }: { roles?: Role[] }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <div className="p-8"><PageSkeleton /></div>;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (user.must_change_password && location.pathname !== "/change-password") return <Navigate to="/change-password" replace />;
  if (roles && !roles.includes(user.role)) return <Navigate to={homeFor(user.role)} replace />;
  return <Outlet />;
}

const portal = (
  <>
    <Route path="dashboard" element={<PortalDashboard />} />
    <Route path="attendance" element={<MarkAttendance />} />
    <Route path="history" element={<HistoryPage />} />
    <Route path="calendar" element={<CalendarPage />} />
    <Route path="profile" element={<Profile />} />
    <Route path="leave" element={<LeavePage />} />
  </>
);

export default function App() {
  const { user, loading } = useAuth();
  return (
    <Suspense fallback={<div className="p-8"><PageSkeleton /></div>}>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<Login />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route element={<RequireRole />}>
          <Route path="/change-password" element={<ChangePassword />} />
        </Route>
        <Route element={<RequireRole roles={["ADMIN"]} />}>
          <Route path="/admin" element={<AdminLayout />}>
            <Route path="dashboard" element={<AdminDashboard />} />
            <Route path="students" element={<People key="students" kind="students" />} />
            <Route path="faculty" element={<People key="faculty" kind="faculty" />} />
            <Route path="staff" element={<People key="staff" kind="staff" />} />
            <Route path="departments" element={<Departments />} />
            <Route path="enrollment" element={<Enrollment />} />
            <Route path="attendance" element={<AttendanceAdmin />} />
            <Route path="location" element={<LocationPage />} />
            <Route path="leaves" element={<LeaveRequests />} />
            <Route path="live" element={<LiveLocation />} />
            <Route path="outside" element={<OutsideCampus />} />
            <Route path="reports" element={<Reports />} />
            <Route path="users" element={<Users />} />
            <Route path="audit-logs" element={<AuditLogs />} />
            <Route path="settings" element={<SettingsPage />} />
          </Route>
        </Route>
        <Route element={<RequireRole roles={["STUDENT"]} />}>
          <Route path="/student" element={<StudentLayout />}>{portal}</Route>
        </Route>
        <Route element={<RequireRole roles={["FACULTY"]} />}>
          <Route path="/faculty" element={<FacultyLayout />}>{portal}<Route path="outside" element={<OutsideCampus />} /></Route>
        </Route>
        <Route element={<RequireRole roles={["STAFF"]} />}>
          <Route path="/staff" element={<EmployeeLayout />}>{portal}</Route>
        </Route>
        <Route path="*" element={loading ? null : <Navigate to={user ? homeFor(user.role) : "/login"} replace />} />
      </Routes>
    </Suspense>
  );
}
