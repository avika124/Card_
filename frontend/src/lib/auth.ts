import { createContext, useContext } from "react";

import type { Role, Session, User } from "@/lib/api/types";

export const REVIEWER_ROLES: readonly Role[] = ["compliance", "legal", "admin"];

export interface AuthValue {
  user: User | null;
  /** True until we know whether a stored session is still valid. */
  loading: boolean;
  isReviewer: boolean;
  isAdmin: boolean;
  signIn: (email: string, password: string) => Promise<User>;
  /** Finish a company sign-in: swap the one-time code from the identity provider's return for a session. */
  completeSso: (code: string) => Promise<User>;
  signOut: () => void;
  /** Replace the session, for example after a password change issues a new one. */
  setSession: (session: Session) => void;
}

export const AuthContext = createContext<AuthValue | null>(null);

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}

/** The signed-in user, for screens that are only ever shown behind sign-in. */
export function useUser(): User {
  const { user } = useAuth();
  if (!user) throw new Error("useUser must be used behind ProtectedRoute");
  return user;
}
