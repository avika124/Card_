import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api/client";
import type { AuditEntry, Operations, Role, User } from "@/lib/api/types";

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
