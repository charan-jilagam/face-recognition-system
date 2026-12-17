import { disablePush } from "./push";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { toast } from "sonner";
import { api, setSessionEndHandler } from "./api";
import type { Member, Role } from "./types";

interface AuthState {
  user: Member | null;
  loading: boolean;
  login: (identifier: string, password: string) => Promise<Member>;
  logout: () => Promise<void>;
  setUser: (user: Member | null) => void;
}

const AuthContext = createContext<AuthState | null>(null);

export const homeFor = (role: Role) => `/${role.toLowerCase()}/dashboard`;

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Member | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.get<Member>("/auth/me").then((r) => setUser(r.data)).catch(() => setUser(null)).finally(() => setLoading(false));
    setSessionEndHandler(() => {
      setUser(null);
      toast.error("Your session has ended. Please sign in again.", { id: "session" });
    });
  }, []);

  const login = useCallback(async (identifier: string, password: string) => {
    const { data } = await api.post<{ user: Member }>("/auth/login", { identifier, password });
    setUser(data.user);
    return data.user;
  }, []);

  const logout = useCallback(async () => {
    await disablePush().catch(() => {});
    await api.post("/auth/logout").catch(() => {});
    setUser(null);
  }, []);

  return <AuthContext.Provider value={{ user, loading, login, logout, setUser }}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
