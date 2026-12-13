import { Navigate, NavLink, Outlet, useMatch, useNavigate } from "react-router-dom";
import { homeFor, useAuth, type RoleName } from "../auth/AuthProvider";
import { useMe } from "../lib/useProject";
import ChatDrawer from "../mesh/ChatDrawer";

const TOP_NAV: Record<RoleName, { to: string; label: string }[]> = {
  PM: [{ to: "/portfolio", label: "Portfolio" }],
  DEVELOPER: [{ to: "/my-tasks", label: "My tasks" }],
  BUSINESS: [{ to: "/epic-status", label: "Epic status" }],
};

/** Project tabs vary by active role. Paths are relative to /p/:projectId. */
const PROJECT_TABS: Record<RoleName, { path: string; label: string }[]> = {
  PM: [
    { path: "overview", label: "Overview" },
    { path: "inbox", label: "Inbox" },
    { path: "board", label: "Board" },
    { path: "health", label: "Health" },
    { path: "governance", label: "Governance" },
    { path: "traceability", label: "Traceability" },
    { path: "reports", label: "Reports" },
    { path: "audit", label: "Audit log" },
    { path: "sources", label: "Sources" },
  ],
  DEVELOPER: [
    { path: "board", label: "Board" },
    { path: "sources", label: "Sources" },
  ],
  BUSINESS: [
    { path: "epic-status", label: "Epic status" },
    { path: "submit", label: "Submit requirement" },
    { path: "tracker", label: "Tracker" },
    { path: "pending", label: "Pending actions" },
    { path: "biz-reports", label: "Reports" },
    { path: "sources", label: "Sources" },
  ],
};

/** Default tab when switching projects. */
export function defaultTabFor(role: RoleName): string {
  switch (role) {
    case "PM":
      return "overview";
    case "DEVELOPER":
      return "board";
    case "BUSINESS":
      return "epic-status";
  }
}

export default function Layout() {
  const { loading, user, activeRole, setActiveRole, signOut } = useAuth();
  const navigate = useNavigate();
  const projectMatch = useMatch("/p/:projectId/*");
  const projectId = projectMatch?.params.projectId;
  const me = useMe(Boolean(user));

  if (loading) return <p className="p-6 text-sm text-slate-500">Loading…</p>;
  if (!user || !activeRole) return <Navigate to="/sign-in" replace />;

  const projects = me.data?.projects ?? [];
  const currentProject = projects.find((p) => p.projectId === projectId);

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 px-6 py-3">
          <div className="flex items-center gap-6">
            <span className="text-lg font-semibold text-slate-900">Moch-E</span>
            <nav className="flex gap-4">
              {TOP_NAV[activeRole].map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  className={({ isActive }) =>
                    `text-sm ${isActive ? "font-medium text-slate-900" : "text-slate-500 hover:text-slate-700"}`
                  }
                >
                  {item.label}
                </NavLink>
              ))}
            </nav>
            {projects.length > 0 && (
              <select
                aria-label="Project"
                value={projectId ?? ""}
                onChange={(e) => {
                  const id = e.target.value;
                  if (id) navigate(`/p/${id}/${defaultTabFor(activeRole)}`);
                }}
                className="rounded-md border border-slate-300 px-2 py-1 text-sm"
              >
                <option value="" disabled>
                  Switch project…
                </option>
                {projects.map((p) => (
                  <option key={p.projectId} value={p.projectId}>
                    {p.name}
                  </option>
                ))}
              </select>
            )}
          </div>
          <div className="flex items-center gap-3">
            {user.groups.length > 1 && (
              <select
                aria-label="Active role"
                value={activeRole}
                onChange={(e) => {
                  const role = e.target.value as RoleName;
                  setActiveRole(role);
                  navigate(homeFor(role));
                }}
                className="rounded-md border border-slate-300 px-2 py-1 text-sm"
              >
                {user.groups.map((group) => (
                  <option key={group} value={group}>
                    {group}
                  </option>
                ))}
              </select>
            )}
            <span className="text-sm text-slate-500">{user.email}</span>
            <button
              onClick={() => void signOut().then(() => navigate("/sign-in"))}
              className="rounded-md border border-slate-300 px-3 py-1 text-sm text-slate-700 hover:bg-slate-100"
            >
              Sign out
            </button>
          </div>
        </div>
        {projectId && (
          <div className="flex flex-wrap items-center gap-1 border-t border-slate-100 px-6 py-2">
            <span className="mr-3 text-sm font-medium text-slate-700">
              {currentProject?.name ?? projectId}
            </span>
            {PROJECT_TABS[activeRole].map((tab) => (
              <NavLink
                key={tab.path}
                to={`/p/${projectId}/${tab.path}`}
                className={({ isActive }) =>
                  `rounded-md px-2.5 py-1 text-sm ${
                    isActive
                      ? "bg-slate-900 text-white"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`
                }
              >
                {tab.label}
              </NavLink>
            ))}
            {activeRole === "DEVELOPER" && (
              <NavLink
                to="/my-tasks"
                className="rounded-md px-2.5 py-1 text-sm text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              >
                My tasks
              </NavLink>
            )}
          </div>
        )}
      </header>
      <main className="mx-auto max-w-6xl p-6">
        <Outlet />
      </main>
      <ChatDrawer />
    </div>
  );
}
