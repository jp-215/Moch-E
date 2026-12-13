import { Navigate, Route, Routes } from "react-router-dom";
import { homeFor, useAuth, type RoleName } from "./auth/AuthProvider";
import SignInPage from "./auth/SignInPage";
import Layout, { defaultTabFor } from "./components/Layout";
import AuditPage from "./pages/AuditPage";
import BizReportsPage from "./pages/BizReportsPage";
import BoardPage from "./pages/BoardPage";
import BusinessLanding from "./pages/BusinessLanding";
import EpicStatusPage from "./pages/EpicStatusPage";
import GovernancePage from "./pages/GovernancePage";
import HealthPage from "./pages/HealthPage";
import InboxPage from "./pages/InboxPage";
import MyTasksPage from "./pages/MyTasksPage";
import OverviewPage from "./pages/OverviewPage";
import PendingActionsPage from "./pages/PendingActionsPage";
import PortfolioPage from "./pages/PortfolioPage";
import ReportsPage from "./pages/ReportsPage";
import RequirementPage from "./pages/RequirementPage";
import SourcesPage from "./pages/SourcesPage";
import SubmitRequirementPage from "./pages/SubmitRequirementPage";
import TaskPage from "./pages/TaskPage";
import TraceabilityPage from "./pages/TraceabilityPage";
import TrackerPage from "./pages/TrackerPage";
import type { ReactElement } from "react";

function RequireRole({ role, children }: { role: RoleName; children: ReactElement }) {
  const { loading, user, activeRole } = useAuth();
  if (loading) return <p className="p-6 text-sm text-slate-500">Loading…</p>;
  if (!user) return <Navigate to="/sign-in" replace />;
  if (!user.groups.includes(role)) return <Navigate to={homeFor(activeRole)} replace />;
  return children;
}

function Home() {
  const { loading, user, activeRole } = useAuth();
  if (loading) return <p className="p-6 text-sm text-slate-500">Loading…</p>;
  if (!user) return <Navigate to="/sign-in" replace />;
  return <Navigate to={homeFor(activeRole)} replace />;
}

/** /p/:projectId with no tab → the active role's default tab. */
function ProjectIndex() {
  const { activeRole } = useAuth();
  if (!activeRole) return <Navigate to="/sign-in" replace />;
  return <Navigate to={defaultTabFor(activeRole)} replace />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/sign-in" element={<SignInPage />} />
      <Route element={<Layout />}>
        <Route
          path="/portfolio"
          element={
            <RequireRole role="PM">
              <PortfolioPage />
            </RequireRole>
          }
        />
        <Route
          path="/my-tasks"
          element={
            <RequireRole role="DEVELOPER">
              <MyTasksPage />
            </RequireRole>
          }
        />
        <Route
          path="/epic-status"
          element={
            <RequireRole role="BUSINESS">
              <BusinessLanding />
            </RequireRole>
          }
        />
        <Route path="/p/:projectId">
          <Route index element={<ProjectIndex />} />
          <Route path="overview" element={<OverviewPage />} />
          <Route
            path="inbox"
            element={
              <RequireRole role="PM">
                <InboxPage />
              </RequireRole>
            }
          />
          <Route
            path="requirements/:reqKey"
            element={
              <RequireRole role="PM">
                <RequirementPage />
              </RequireRole>
            }
          />
          <Route path="board" element={<BoardPage />} />
          <Route path="tasks/:taskKey" element={<TaskPage />} />
          <Route
            path="health"
            element={
              <RequireRole role="PM">
                <HealthPage />
              </RequireRole>
            }
          />
          <Route
            path="governance"
            element={
              <RequireRole role="PM">
                <GovernancePage />
              </RequireRole>
            }
          />
          <Route
            path="traceability"
            element={
              <RequireRole role="PM">
                <TraceabilityPage />
              </RequireRole>
            }
          />
          <Route
            path="reports"
            element={
              <RequireRole role="PM">
                <ReportsPage />
              </RequireRole>
            }
          />
          <Route path="audit" element={<AuditPage />} />
          <Route path="epic-status" element={<EpicStatusPage />} />
          <Route
            path="submit"
            element={
              <RequireRole role="BUSINESS">
                <SubmitRequirementPage />
              </RequireRole>
            }
          />
          <Route
            path="tracker"
            element={
              <RequireRole role="BUSINESS">
                <TrackerPage />
              </RequireRole>
            }
          />
          <Route
            path="pending"
            element={
              <RequireRole role="BUSINESS">
                <PendingActionsPage />
              </RequireRole>
            }
          />
          <Route
            path="biz-reports"
            element={
              <RequireRole role="BUSINESS">
                <BizReportsPage />
              </RequireRole>
            }
          />
          <Route path="sources" element={<SourcesPage />} />
        </Route>
      </Route>
      <Route path="*" element={<Home />} />
    </Routes>
  );
}
