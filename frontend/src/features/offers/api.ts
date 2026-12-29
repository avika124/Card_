import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api/client";
import type { CardType, OfferData, OfferOptions, OfferSummary, OfferTemplate, OfferView, Tier } from "@/lib/api/types";

/** Every offer query starts with this. */
const OFFERS = ["offers"] as const;
export const offerKey = (id: string) => [...OFFERS, "one", id] as const;

export function useOfferOptions() {
  return useQuery({
    queryKey: [...OFFERS, "options"],
    queryFn: ({ signal }) => api.get<OfferOptions>("/offers/options", signal),
    staleTime: Infinity,
  });
}

export function useOffers() {
  return useQuery({
    queryKey: [...OFFERS, "list"],
    queryFn: ({ signal }) => api.get<{ offers: OfferSummary[] }>("/offers", signal),
    select: (data) => data.offers,
  });
}

/** One offer with its document and checks. Polls while its review is still being analysed. */
export function useOffer(id: string) {
  return useQuery({
    queryKey: offerKey(id),
    queryFn: ({ signal }) => api.get<OfferView>(`/offers/${id}`, signal),
    refetchInterval: (query) => (query.state.data?.offer.submission_status === "analyzing" ? 5_000 : false),
    // What the server sends back is only used to start the form; refetching in the background must not reset it.
    refetchOnWindowFocus: (query) => query.state.data?.offer.status === "submitted",
  });
}

export function useCreateOffer() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { name: string; tier: Tier; card_type: CardType }) => api.post<OfferView>("/offers", input),
    onSuccess: (view) => {
      queryClient.setQueryData(offerKey(view.offer.id), view);
      return queryClient.invalidateQueries({ queryKey: [...OFFERS, "list"] });
    },
  });
}

/** Save the offer as entered. The reply carries the document and every check for it. */
export function saveOffer(id: string, data: OfferData): Promise<OfferView> {
  return api.post<OfferView>(`/offers/${id}`, { data });
}

function useOfferAction(id: string, action: "submit" | "reopen") {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api.post<OfferView>(`/offers/${id}/${action}`),
    onSuccess: (view) => {
      queryClient.setQueryData(offerKey(id), view);
      // A sent offer is a new document in the review queue.
      return Promise.all([
        queryClient.invalidateQueries({ queryKey: [...OFFERS, "list"] }),
        queryClient.invalidateQueries({ queryKey: ["submissions"] }),
      ]);
    },
  });
}

export const useSubmitOffer = (id: string) => useOfferAction(id, "submit");
export const useReopenOffer = (id: string) => useOfferAction(id, "reopen");

export function useDeleteOffer() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.delete(`/offers/${id}`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: [...OFFERS, "list"] }),
  });
}

export function useDraftCopy(id: string) {
  return useMutation({
    mutationFn: () => api.post<{ headline: string; opening: string }>(`/offers/${id}/draft-copy`),
  });
}

export function exportOffer(id: string, name: string, format: "docx" | "pdf", approved: boolean): Promise<void> {
  const safe = name.replace(/[^a-z0-9]+/gi, "-").replace(/^-|-$/g, "") || "offer";
  return api.download(`/offers/${id}/export?format=${format}`, `${safe}${approved ? "" : "-DRAFT"}.${format}`);
}

export function useOfferTemplate() {
  return useQuery({
    queryKey: [...OFFERS, "template"],
    queryFn: ({ signal }) => api.get<OfferTemplate>("/offers/template", signal),
  });
}

export function useAddWording() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { block_key: string; text: string }) => api.post<{ id: string }>("/offers/wordings", input),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: OFFERS }),
  });
}

export function useRemoveWording() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.delete(`/offers/wordings/${id}`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: OFFERS }),
  });
}
