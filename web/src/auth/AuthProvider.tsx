import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { fetchAuthSession, signOut as amplifySignOut } from "aws-amplify/auth";

export type RoleName = "PM" | "DEVELOPER" | "BUSINESS";

export interface SessionUser {
  userId: string;
  email: string;
  groups: RoleName[];
}

interface AuthState {
  loading: boolean;
  user: SessionUser | null;
  activeRole: RoleName | null;
  setActiveRole: (role: RoleName) => void;
  refresh: () => Promise<void>;
  signOut: () => Promise<void>;
  getIdToken: () => Promise<string>;
}

const AuthContext = createContext<AuthState | null>(null);

const ROLE_KEY = "moche.activeRole";

function parseGroups(payload: Record<string, unknown>): RoleName[] {
  const raw = payload["cognito:groups"];
  const names = Array.isArray(raw) ? raw.map(String) : [];
  const valid: RoleName[] = ["PM", "DEVELOPER", "BUSINESS"];
  return valid.filter((role) => names.includes(role));
}

export async function getIdTokenOrThrow(): Promise<string> {
  const session = await fetchAuthSession();
  const token = session.tokens?.idToken?.toString();
  if (!token) throw new Error("Not signed in.");
  return token;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [loading, setLoading] = useState(true);
  const [user, setUser] = useState<SessionUser | null>(null);
  const [activeRole, setActiveRoleState] = useState<RoleName | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const session = await fetchAuthSession();
      const idToken = session.tokens?.idToken;
      if (!idToken) {
        setUser(null);
        setActiveRoleState(null);
        return;
      }
      const payload = idToken.payload as Record<string, unknown>;
      const groups = parseGroups(payload);
      const sessionUser: SessionUser = {
        userId: String(payload["sub"] ?? ""),
        email: String(payload["email"] ?? ""),
        groups,
      };
      setUser(sessionUser);
      const stored = localStorage.getItem(ROLE_KEY) as RoleName | null;
      setActiveRoleState(stored && groups.includes(stored) ? stored : (groups[0] ?? null));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const setActiveRole = useCallback((role: RoleName) => {
    localStorage.setItem(ROLE_KEY, role);
    setActiveRoleState(role);
  }, []);

  const signOut = useCallback(async () => {
    await amplifySignOut();
    localStorage.removeItem(ROLE_KEY);
    setUser(null);
    setActiveRoleState(null);
  }, []);

  const value = useMemo<AuthState>(
    () => ({
      loading,
      user,
      activeRole,
      setActiveRole,
      refresh,
      signOut,
      getIdToken: getIdTokenOrThrow,
    }),
    [loading, user, activeRole, setActiveRole, refresh, signOut],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

/** The landing route for a role (§10). */
export function homeFor(role: RoleName | null): string {
  switch (role) {
    case "PM":
      return "/portfolio";
    case "DEVELOPER":
      return "/my-tasks";
    case "BUSINESS":
      return "/epic-status";
    default:
      return "/sign-in";
  }
}
