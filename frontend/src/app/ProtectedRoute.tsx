import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";

import { PageLoading } from "@/components/ui/feedback";
import type { Role } from "@/lib/api/types";
import { useAuth } from "@/lib/auth";

interface Props {
  /** Limit the page to these roles; anyone else is sent to the dashboard. */
  roles?: readonly Role[];
  children: ReactNode;
}

export function ProtectedRoute({ roles, children }: Props) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) return <PageLoading />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  // An account that must replace its password can reach nothing else until it has.
  if (user.must_change_password && location.pathname !== "/change-password") {
    return <Navigate to="/change-password" replace />;
  }
  if (roles && !roles.includes(user.role)) return <Navigate to="/" replace />;
  return children;
}
