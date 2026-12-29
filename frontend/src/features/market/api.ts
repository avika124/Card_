import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api/client";
import type {
  IndustryPricing,
  MarketChange,
  MarketHealth,
  MarketHealthCard,
  PricingHistory,
  Tier,
  TierFilter,
  WordingComparison,
  WordingDetail,
  WordingOverview,
} from "@/lib/api/types";

/** Every market query starts with this, so one refresh updates them all. */
const MARKET = ["market"] as const;

/** Industry pricing. Polls while a read is running so the page updates by itself. */
export function useIndustryPricing(tier: TierFilter) {
  return useQuery({
    queryKey: [...MARKET, "pricing", tier],
    queryFn: ({ signal }) => api.get<IndustryPricing>(`/market/pricing?tier=${tier}`, signal),
    refetchInterval: (query) => (query.state.data?.refreshing ? 5_000 : false),
    placeholderData: (previous) => previous,
  });
}

export function usePricingHistory(term: string, tier: TierFilter) {
  return useQuery({
    queryKey: [...MARKET, "history", term, tier],
    queryFn: ({ signal }) => api.get<PricingHistory>(`/market/pricing/history?term=${encodeURIComponent(term)}&tier=${tier}`, signal),
    enabled: term !== "",
  });
}

export function useMarketChanges(days = 30) {
  return useQuery({
    queryKey: [...MARKET, "changes", days],
    queryFn: ({ signal }) => api.get<{ days: number; changes: MarketChange[] }>(`/market/changes?days=${days}`, signal),
    select: (data) => data.changes,
  });
}

export function useMarketHealth() {
  return useQuery({
    queryKey: [...MARKET, "health"],
    queryFn: ({ signal }) => api.get<MarketHealth>("/market/health", signal),
    refetchInterval: (query) => (query.state.data?.refreshing ? 5_000 : false),
  });
}

export function useRefreshMarket() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api.post<{ started: boolean; reason?: string }>("/revenue/market/refresh"),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: MARKET }),
  });
}

export function useWordingOverview() {
  return useQuery({
    queryKey: [...MARKET, "wording"],
    queryFn: ({ signal }) => api.get<WordingOverview>("/market/wording", signal),
  });
}

export function useWordingDetail(clauseType: string) {
  return useQuery({
    queryKey: [...MARKET, "wording", clauseType],
    queryFn: ({ signal }) => api.get<WordingDetail>(`/market/wording/${encodeURIComponent(clauseType)}`, signal),
  });
}

export function useCompareWording() {
  return useMutation({
    mutationFn: (input: { text: string; clause_type?: string }) => api.post<WordingComparison>("/market/wording/compare", input),
  });
}

export interface NewSource {
  issuer: string;
  card_name: string;
  tier: Tier;
  marketing_url: string;
  terms_url: string;
}

export function useAddSource() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: NewSource) => api.post<MarketHealthCard>("/market/sources", body),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: MARKET }),
  });
}

export function useSetSourceActive() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ cardKey, active }: { cardKey: string; active: boolean }) =>
      api.post(`/market/sources/${encodeURIComponent(cardKey)}/active`, { is_active: active }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: MARKET }),
  });
}
