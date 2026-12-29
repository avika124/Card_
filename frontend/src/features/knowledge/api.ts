import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api/client";
import type {
  KnowledgeHit,
  KnowledgePreset,
  KnowledgeStats,
  MemoryDocument,
  MemoryStats,
  MonitorRun,
  Watch,
} from "@/lib/api/types";

// ── Company memory ─────────────────────────────────────────────────────────

export function useMemoryStats() {
  return useQuery({
    queryKey: ["memory", "stats"],
    queryFn: ({ signal }) => api.get<MemoryStats>("/memory/stats", signal),
  });
}

export function useMemoryDocuments() {
  return useQuery({
    queryKey: ["memory", "documents"],
    queryFn: ({ signal }) => api.get<{ documents: MemoryDocument[] }>("/memory/documents", signal),
    select: (data) => data.documents,
  });
}

function useMemoryChange<TInput, TResult>(mutationFn: (input: TInput) => Promise<TResult>) {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn, onSuccess: () => queryClient.invalidateQueries({ queryKey: ["memory"] }) });
}

export const useAddMemoryDocument = () =>
  useMemoryChange((form: FormData) => api.post<{ chunks_added: number; source: string }>("/memory/documents", form));

export const useDeleteMemoryDocument = () =>
  useMemoryChange((source: string) => api.delete(`/memory/documents/${encodeURIComponent(source)}`));

export const useLoadMemorySamples = () =>
  useMemoryChange((_: void) => api.post<{ loaded: string[] }>("/memory/bulk-load-samples"));

// ── Regulations knowledge base ─────────────────────────────────────────────

export function useKnowledgeStats() {
  return useQuery({
    queryKey: ["kb", "stats"],
    queryFn: ({ signal }) => api.get<KnowledgeStats>("/kb/stats", signal),
  });
}

export function useKnowledgeSources() {
  return useQuery({
    queryKey: ["kb", "sources"],
    queryFn: ({ signal }) => api.get<{ sources: string[] }>("/kb/sources", signal),
    select: (data) => data.sources,
  });
}

export function useKnowledgePresets() {
  return useQuery({
    queryKey: ["kb", "presets"],
    queryFn: ({ signal }) => api.get<{ presets: KnowledgePreset[] }>("/kb/presets", signal),
    select: (data) => data.presets,
    staleTime: Infinity,
  });
}

function useKnowledgeChange<TInput, TResult>(mutationFn: (input: TInput) => Promise<TResult>) {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn, onSuccess: () => queryClient.invalidateQueries({ queryKey: ["kb"] }) });
}

export const useLoadPreset = () =>
  useKnowledgeChange((name: string) => api.post<{ chunks_added: number }>("/kb/load-preset", { name }));

export const useAddKnowledgeFile = () =>
  useKnowledgeChange((form: FormData) => api.post<{ chunks_added: number }>("/kb/ingest", form));

export const useAddKnowledgeUrl = () =>
  useKnowledgeChange((body: { url: string; source: string; regulation: string }) =>
    api.post<{ chunks_added: number }>("/kb/ingest-url", body),
  );

export const useDeleteKnowledgeSource = () =>
  useKnowledgeChange((source: string) => api.delete(`/kb/sources/${encodeURIComponent(source)}`));

export function useKnowledgeSearch() {
  return useMutation({
    mutationFn: (query: string) =>
      api.get<{ results: KnowledgeHit[] }>(`/kb/retrieve?q=${encodeURIComponent(query)}&top_k=5`).then((data) => data.results),
  });
}

// ── Regulator monitor ──────────────────────────────────────────────────────

export function useWatches() {
  return useQuery({
    queryKey: ["watches"],
    queryFn: ({ signal }) => api.get<{ watches: Watch[] }>("/reg-monitor/watches", signal),
    select: (data) => data.watches,
  });
}

function useWatchChange<TInput, TResult>(mutationFn: (input: TInput) => Promise<TResult>) {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn, onSuccess: () => queryClient.invalidateQueries({ queryKey: ["watches"] }) });
}

export const useRunMonitor = () => useWatchChange((_: void) => api.post<MonitorRun>("/reg-monitor/run-check"));
export const useSeedWatches = () => useWatchChange((_: void) => api.post("/reg-monitor/seed-defaults"));
export const useAddWatch = () =>
  useWatchChange((body: { url: string; name: string; regulation: string }) => api.post("/reg-monitor/watches", body));
