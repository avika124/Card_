import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

import { api, getToken, onSessionEnd, setToken } from "@/lib/api/client";
import type { Session, User } from "@/lib/api/types";
import { AuthContext, REVIEWER_ROLES, type AuthValue } from "@/lib/auth";
import { takeBrowserKey } from "@/lib/sso-key";

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(() => Boolean(getToken()));

  const clear = useCallback(() => {
    setToken("");
    setUser(null);
    queryClient.clear(); // nothing from one account may be shown to the next
  }, [queryClient]);

  useEffect(() => {
    onSessionEnd(clear);
    if (!getToken()) return;
    api
      .get<User>("/auth/me")
      .then(setUser)
      // An ended session (401) is cleared by onSessionEnd. A dropped connection is not a
      // reason to forget the session: reloading once the server is back restores it.
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [clear]);

  const value = useMemo<AuthValue>(() => {
    const setSession = (session: Session) => {
      setToken(session.token);
      setUser(session.user);
    };
    return {
      user,
      loading,
      isReviewer: !!user && REVIEWER_ROLES.includes(user.role),
      isAdmin: user?.role === "admin",
      async signIn(email, password) {
        const session = await api.post<Session>("/auth/login", { email, password });
        queryClient.clear();
        setSession(session);
        return session.user;
      },
      async completeSso(code) {
        const browserKey = takeBrowserKey();
        if (!browserKey) throw new Error("That sign-in was not started in this browser tab. Start again.");
        const session = await api.post<Session>("/auth/sso/exchange", { code, browser_key: browserKey });
        queryClient.clear();
        setSession(session);
        return session.user;
      },
      signOut() {
        api.post("/auth/logout").catch(() => {});
        clear();
      },
      setSession,
    };
  }, [user, loading, clear, queryClient]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
