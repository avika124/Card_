import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api/client";
import type { AccuracyOverview, AuditChain, AuditEntry, Operations, Role, SecurityOverview, SsoConnection, User } from "@/lib/api/types";

export function useAuditLog() {
  return useQuery({
    queryKey: ["audit-log"],
    queryFn: ({ signal }) => api.get<{ entries: AuditEntry[] }>("/audit-log?limit=500", signal),
    select: (data) => data.entries,
  });
}

const USERS = ["users"] as const;

export function useUsers({ enabled = true }: { enabled?: boolean } = {}) {
  return useQuery({
    enabled,
    queryKey: USERS,
    queryFn: ({ signal }) => api.get<{ users: User[] }>("/auth/users", signal),
    select: (data) => data.users,
  });
}

function useUserChange<TInput>(mutationFn: (input: TInput) => Promise<unknown>) {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn, onSuccess: () => queryClient.invalidateQueries({ queryKey: USERS }) });
}

export interface NewUser {
  email: string;
  name: string;
  role: Role;
  department: string;
  password: string;
}

export const useAddUser = () => useUserChange((body: NewUser) => api.post("/auth/users", body));
export const useSetUserActive = () =>
  useUserChange(({ id, active }: { id: string; active: boolean }) => api.post(`/auth/users/${id}/active`, { active }));
export const useResetPassword = () =>
  useUserChange(({ id, password }: { id: string; password: string }) => api.post(`/auth/users/${id}/reset-password`, { password }));

/** Forget which identity at the provider an account is tied to; the next company sign-in ties it afresh. */
export const useUnlinkSso = () => useUserChange((id: string) => api.post(`/auth/users/${id}/unlink-sso`));

export function useTestSlack() {
  return useMutation({ mutationFn: () => api.post<{ ok: boolean }>("/settings/test-slack") });
}

/** Background work. Refreshes every ten seconds while the page is open. */
export function useOperations() {
  return useQuery({
    queryKey: ["operations"],
    queryFn: ({ signal }) => api.get<Operations>("/admin/operations", signal),
    refetchInterval: 10_000,
  });
}

/** Re-checks every seal of the audit log on the server. */
export function useAuditChain() {
  return useQuery({
    queryKey: ["audit-log", "verify"],
    queryFn: ({ signal }) => api.get<AuditChain>("/audit-log/verify", signal),
  });
}

const SECURITY = ["security"] as const;

export function useSecurity() {
  return useQuery({ queryKey: SECURITY, queryFn: ({ signal }) => api.get<SecurityOverview>("/admin/security", signal) });
}

export interface SsoSettings {
  issuer: string;
  client_id: string;
  /** Empty keeps the secret already saved. */
  client_secret: string;
  domains: string[];
  default_role: Role;
  enabled: boolean;
  required: boolean;
}

function useSsoChange<TInput>(mutationFn: (input: TInput) => Promise<SsoConnection>) {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn, onSuccess: () => queryClient.invalidateQueries({ queryKey: SECURITY }) });
}

export const useSaveSso = () => useSsoChange((body: SsoSettings) => api.post<SsoConnection>("/admin/sso", body));
export const useRemoveSso = () => useSsoChange(() => api.delete<SsoConnection>("/admin/sso"));

export function useTestSso() {
  return useMutation({ mutationFn: (issuer: string) => api.post<{ ok: boolean; detail: string }>("/admin/sso/test", { issuer }) });
}

const ACCURACY = ["accuracy"] as const;

/** The accuracy check. Refreshes every five seconds while a run is in progress. */
export function useAccuracy() {
  return useQuery({
    queryKey: ACCURACY,
    queryFn: ({ signal }) => api.get<AccuracyOverview>("/accuracy", signal),
    refetchInterval: (query) => (query.state.data?.running ? 5_000 : false),
  });
}

export function useStartAccuracyRun() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api.post<{ id: string }>("/accuracy/runs"),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ACCURACY }),
  });
}
