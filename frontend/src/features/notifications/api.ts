import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api/client";
import type { Notification } from "@/lib/api/types";

const KEY = ["notifications"] as const;

export function useNotifications() {
  return useQuery({
    queryKey: KEY,
    queryFn: ({ signal }) => api.get<{ notifications: Notification[] }>("/notifications", signal),
    select: (data) => data.notifications,
    refetchInterval: 60_000,
  });
}

export function useMarkNotificationsRead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api.post("/notifications/mark-read"),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: KEY }),
  });
}
