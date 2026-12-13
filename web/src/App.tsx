import { Navigate, Route, Routes } from "react-router-dom";
import { homeFor, useAuth, type RoleName } from "./auth/AuthProvider";
import SignInPage from "./auth/SignInPage";
import Layout from "./components/Layout";
import EpicStatusPage from "./pages/EpicStatusPage";
import MyTasksPage from "./pages/MyTasksPage";
import PortfolioPage from "./pages/PortfolioPage";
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
              <EpicStatusPage />
            </RequireRole>
          }
        />
      </Route>
      <Route path="*" element={<Home />} />
    </Routes>
  );
}
