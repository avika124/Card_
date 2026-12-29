import { useMutation } from "@tanstack/react-query";

import { api } from "@/lib/api/client";
import type { PricingResult } from "@/lib/api/types";

export type PricingInput = { text: string; accounts: number } | { submission_id: string; accounts: number };

export function useCheckPricing() {
  return useMutation({
    mutationFn: (input: PricingInput) => api.post<PricingResult>("/revenue/analyze", input),
  });
}
