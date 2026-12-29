import type { IndustryFigure, OfferCheck, OfferField, OfferFieldUnit, OfferSummary, WordingUsage } from "@/lib/api/types";
import { plural, STATUS_LABEL } from "@/lib/format";

const trim = (value: number) => value.toFixed(2).replace(/\.?0+$/, "");

/** A figure as a person reads it: 19.99%, $40, 25 days. */
export function formatFigure(unit: OfferFieldUnit, value: number): string {
  switch (unit) {
    case "percent":
    case "rate":
      return `${trim(value)}%`;
    case "usd":
      return `$${value.toLocaleString("en-US", { minimumFractionDigits: Number.isInteger(value) ? 0 : 2, maximumFractionDigits: 2 })}`;
    case "days":
      return `${trim(value)} days`;
    case "months":
      return `${trim(value)} months`;
    case "amount":
      return value.toLocaleString("en-US");
  }
}

/** What goes after (or before) the number in its box. */
export const UNIT_AFFIX: Record<OfferFieldUnit, { before?: string; after?: string }> = {
  percent: { after: "%" },
  rate: { after: "%" },
  usd: { before: "$" },
  days: { after: "days" },
  months: { after: "months" },
  amount: {},
};

/** "Industry median 19.99% across 5 cards", or nothing when issuers do not publish it. */
export function industryNote(field: OfferField, figure: IndustryFigure | undefined): string {
  if (!figure) return "";
  const where = figure.scope === "tier" ? "in this tier" : "across all tiers";
  return `Industry median ${formatFigure(field.unit, figure.median)} (${plural(figure.cards, "card")} ${where})`;
}

export function limitNote(field: OfferField): string {
  if (!field.limit) return "";
  return field.citation ? `Limit: ${field.limit} (${field.citation})` : field.limit;
}

/** The first failing check about a form field, as the message under it. */
export function fieldProblem(checks: OfferCheck[], key: string): string | undefined {
  return checks.find((check) => check.status === "fail" && check.fields.includes(key))?.detail;
}

export function usage(value: WordingUsage): string {
  if (!value.of) return "";
  return value.issuers ? `Worded this way by ${value.issuers} of ${plural(value.of, "issuer")} read` : "No issuer read words it this way";
}

/** Where an offer stands, in a word or two. */
export function offerStatus(offer: Pick<OfferSummary, "status" | "submission_status">): { text: string; tone: "plain" | "good" | "bad" | "waiting" } {
  if (offer.status === "draft") return { text: "Draft", tone: "plain" };
  switch (offer.submission_status) {
    case "approved":
      return { text: "Approved", tone: "good" };
    case "rejected":
      return { text: "Rejected", tone: "bad" };
    case "failed":
      return { text: "Analysis failed", tone: "bad" };
    case null:
      return { text: "Sent for review", tone: "waiting" };
    default:
      return { text: STATUS_LABEL[offer.submission_status], tone: "waiting" };
  }
}

export const REQUIREMENT_LABEL = {
  required: "Required",
  conditional: "Required when it applies",
  recommended: "Recommended",
  optional: "Optional",
} as const;

/** The checks summed up in a sentence. */
export function checksSentence(summary: { fail: number; confirm: number; pass: number }): string {
  const confirm = summary.confirm ? ` ${plural(summary.confirm, "item needs", "items need")} a person to confirm.` : "";
  if (summary.fail) return `${plural(summary.fail, "check fails", "checks fail")}.${confirm}`;
  return `All ${summary.pass} automatic checks pass.${confirm}`;
}
