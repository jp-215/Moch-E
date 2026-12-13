import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { homeFor, useAuth, type RoleName } from "../auth/AuthProvider";

const NAV: Record<RoleName, { to: string; label: string }[]> = {
  PM: [{ to: "/portfolio", label: "Portfolio" }],
  DEVELOPER: [{ to: "/my-tasks", label: "My tasks" }],
  BUSINESS: [{ to: "/epic-status", label: "Epic status" }],
};

export default function Layout() {
  const { user, activeRole, setActiveRole, signOut } = useAuth();
  const navigate = useNavigate();
  if (!user || !activeRole) return null;

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-3">
        <div className="flex items-center gap-6">
          <span className="text-lg font-semibold text-slate-900">Moch-E</span>
          <nav className="flex gap-4">
            {NAV[activeRole].map((item) => (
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
      </header>
      <main className="mx-auto max-w-5xl p-6">
        <Outlet />
      </main>
    </div>
  );
}
