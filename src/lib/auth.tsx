"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import {
  getMeApi,
  type UserProfile,
  type UserRole,
} from "@/lib/api";

interface AuthContextValue {
  user: UserProfile | null;
  accessToken: string | null;
  ready: boolean;
  setSession: (tokens: {
    accessToken: string;
    refreshToken?: string | null;
    user: UserProfile;
  }) => void;
  logout: () => void;
  hasAnyRole: (roles: UserRole[]) => boolean;
}

const GOVERNANCE_ROLES: UserRole[] = ["ADMIN", "A3", "N1", "N2", "N3"];

const AuthContext = createContext<AuthContextValue | null>(null);

export function isGovernanceRole(role?: UserRole | null): boolean {
  if (!role) return false;
  return GOVERNANCE_ROLES.includes(role);
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [ready, setReady] = useState(false);

  const logout = useCallback(() => {
    window.localStorage.removeItem("r13_access_token");
    window.localStorage.removeItem("r13_refresh_token");
    window.localStorage.removeItem("r13_user");
    setAccessToken(null);
    setUser(null);
  }, []);

  const setSession = useCallback(
    (tokens: {
      accessToken: string;
      refreshToken?: string | null;
      user: UserProfile;
    }) => {
      window.localStorage.setItem("r13_access_token", tokens.accessToken);
      if (tokens.refreshToken) {
        window.localStorage.setItem("r13_refresh_token", tokens.refreshToken);
      }
      window.localStorage.setItem("r13_user", JSON.stringify(tokens.user));
      setAccessToken(tokens.accessToken);
      setUser(tokens.user);
    },
    [],
  );

  useEffect(() => {
    let active = true;
    const storedToken = window.localStorage.getItem("r13_access_token");
    const storedUserRaw = window.localStorage.getItem("r13_user");

    if (!storedToken) {
      queueMicrotask(() => {
        if (active) setReady(true);
      });
      return () => {
        active = false;
      };
    }

    queueMicrotask(() => {
      if (!active) return;
      setAccessToken(storedToken);
      if (storedUserRaw) {
        try {
          setUser(JSON.parse(storedUserRaw) as UserProfile);
        } catch {
          window.localStorage.removeItem("r13_user");
        }
      }
    });

    getMeApi(storedToken)
      .then((profile) => {
        if (!active) return;
        setUser(profile);
        window.localStorage.setItem("r13_user", JSON.stringify(profile));
      })
      .catch(() => {
        if (!active) return;
        logout();
      })
      .finally(() => {
        if (active) setReady(true);
      });

    return () => {
      active = false;
    };
  }, [logout]);

  const hasAnyRole = useCallback(
    (roles: UserRole[]) => {
      if (!user) return false;
      if (user.role === "ADMIN") return true;
      return roles.includes(user.role);
    },
    [user],
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      accessToken,
      ready,
      setSession,
      logout,
      hasAnyRole,
    }),
    [user, accessToken, ready, setSession, logout, hasAnyRole],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
