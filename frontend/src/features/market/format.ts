import type { IndustryCard, MarketStat, TermUnit } from "@/lib/api/types";

const trim = (value: number) => value.toFixed(2).replace(/\.?0+$/, "");

/** A figure as a person reads it: 18.74%, $40, 15 months. */
export function formatTerm(unit: TermUnit, value: number): string {
  switch (unit) {
    case "percent":
      return `${trim(value)}%`;
    case "usd":
      return `$${value.toFixed(2).replace(/\.00$/, "")}`;
    case "months":
      return `${trim(value)} months`;
    case "days":
      return `${trim(value)} days`;
    case "share":
      return `${Math.round(value * 100)}%`;
  }
}

/** A yes-or-no term is summarised as a count: "5 of 6 cards". */
export function shareOfCards(stat: MarketStat): string {
  return `${Math.round(stat.mean * stat.cards)} of ${stat.cards} cards`;
}

/** "18.74% – 28.24%" for a card, or null when either end is missing. */
export function cardRange(card: IndustryCard, low: string, high: string): string | null {
  const from = card.terms[low];
  const to = card.terms[high];
  if (!from || !to) return null;
  return from.value === to.value ? formatTerm("percent", from.value) : `${formatTerm("percent", from.value)} – ${formatTerm("percent", to.value)}`;
}

/** "Either $5 or 5%" style fees: the percentage and the minimum. */
export function cardFee(card: IndustryCard, percent: string, minimum: string): string | null {
  const rate = card.terms[percent];
  if (!rate) return null;
  if (rate.value === 0) return "None";
  const floor = card.terms[minimum];
  return floor && floor.value > 0 ? `${formatTerm("percent", rate.value)}, min. ${formatTerm("usd", floor.value)}` : formatTerm("percent", rate.value);
}

export function usedBy(count: number, total: number): string {
  return `Used by ${count} of ${total} ${total === 1 ? "issuer" : "issuers"}`;
}

/** How alike two clauses are, in words. */
export function closeness(score: number): string {
  if (score >= 0.95) return "Same wording";
  if (score >= 0.8) return "Very close";
  if (score >= 0.6) return "Similar";
  return "Loosely similar";
}

export const GROUP_LABEL: Record<MarketStat["group"], string> = { rates: "Interest rates", fees: "Fees", rewards: "Rewards" };
