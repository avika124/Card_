import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api/client";
import type {
  Analytics,
  Decision,
  DocTypes,
  RegulationCatalog,
  SubmissionDetail,
  SubmissionProgress,
  SubmissionSummary,
} from "@/lib/api/types";

export const submissionKeys = {
  all: ["submissions"] as const,
  list: (mine: boolean) => ["submissions", "list", { mine }] as const,
  detail: (id: string) => ["submissions", "detail", id] as const,
  progress: (id: string) => ["submissions", "progress", id] as const,
  analytics: ["analytics"] as const,
};

/** Every submission the signed-in person may see (their own, for submitters). */
export function useSubmissions({ mine = false }: { mine?: boolean } = {}) {
  return useQuery({
    queryKey: submissionKeys.list(mine),
    queryFn: ({ signal }) =>
      api.get<{ submissions: SubmissionSummary[] }>(`/submissions${mine ? "?mine=true" : ""}`, signal),
    select: (data) => data.submissions,
    // While any document is still being analysed, keep the list fresh.
    refetchInterval: (query) =>
      query.state.data?.submissions.some((row) => row.status === "analyzing") ? 5_000 : false,
  });
}

export function useSubmission(id: string) {
  return useQuery({
    queryKey: submissionKeys.detail(id),
    queryFn: ({ signal }) => api.get<SubmissionDetail>(`/submissions/${id}`, signal),
  });
}

/** Polls the analysis while it runs. Stops once it has finished or failed. */
export function useSubmissionProgress(id: string, enabled: boolean) {
  return useQuery({
    queryKey: submissionKeys.progress(id),
    queryFn: ({ signal }) => api.get<SubmissionProgress>(`/submissions/${id}/status`, signal),
    enabled,
    refetchInterval: (query) => (query.state.data?.done ? false : 3_000),
    // A dropped request while polling is not worth an error screen: the next poll retries.
    retry: true,
  });
}

export function useAnalytics() {
  return useQuery({
    queryKey: submissionKeys.analytics,
    queryFn: ({ signal }) => api.get<Analytics>("/analytics", signal),
  });
}

export function useRegulations() {
  return useQuery({
    queryKey: ["regulations"],
    queryFn: ({ signal }) => api.get<{ regulations: RegulationCatalog }>("/regulations", signal),
    select: (data) => data.regulations,
    staleTime: Infinity,
  });
}

export function useDocTypes() {
  return useQuery({
    queryKey: ["doc-types"],
    queryFn: ({ signal }) => api.get<{ doc_types: DocTypes }>("/memory/doc-types", signal),
    select: (data) => data.doc_types,
    staleTime: Infinity,
  });
}

export function useSubmitDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (form: FormData) => api.post<{ id: string }>("/submissions", form),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: submissionKeys.all }),
  });
}

function useRefreshAfterChange(id: string) {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: submissionKeys.all }),
      queryClient.invalidateQueries({ queryKey: submissionKeys.analytics }),
      queryClient.invalidateQueries({ queryKey: submissionKeys.detail(id) }),
    ]);
}

export function useRecordDecision(id: string) {
  const refresh = useRefreshAfterChange(id);
  return useMutation({
    mutationFn: (body: { decision: Decision; notes: string }) => api.post(`/submissions/${id}/review`, body),
    onSuccess: refresh,
  });
}

export function useMarkFalsePositive(id: string) {
  const refresh = useRefreshAfterChange(id);
  return useMutation({
    mutationFn: ({ kind, itemId }: { kind: "findings" | "conflicts"; itemId: string }) =>
      api.post(`/${kind}/${itemId}/false-positive`),
    onSuccess: refresh,
  });
}
