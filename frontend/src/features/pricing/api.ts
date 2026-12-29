import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api/client";
import type { MarketSnapshot, PricingResult } from "@/lib/api/types";

const MARKET = ["market"] as const;

/** Competitor pricing. Polls while a refresh is running so the page updates by itself. */
export function useMarket() {
  return useQuery({
    queryKey: MARKET,
    queryFn: ({ signal }) => api.get<MarketSnapshot>("/revenue/market", signal),
    refetchInterval: (query) => (query.state.data?.refreshing ? 4_000 : false),
  });
}

export function useRefreshMarket() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api.post<{ started: boolean; reason?: string }>("/revenue/market/refresh"),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: MARKET }),
  });
}

export type PricingInput = { text: string; accounts: number } | { submission_id: string; accounts: number };

export function useCheckPricing() {
  return useMutation({
    mutationFn: (input: PricingInput) => api.post<PricingResult>("/revenue/analyze", input),
  });
}
