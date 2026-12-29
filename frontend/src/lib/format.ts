/** Turning raw values into the words and numbers people read. */
import type { Decision, Priority, Role, Severity, SubmissionStatus, Tier } from "@/lib/api/types";

const DATE = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short", year: "numeric" });
const DATE_TIME = new Intl.DateTimeFormat(undefined, {
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "numeric",
  minute: "2-digit",
});
const RELATIVE = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });
const NUMBER = new Intl.NumberFormat();
const COMPACT = new Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 });

function parse(value: string | null | undefined): Date | null {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function formatDate(value: string | null | undefined, fallback = "—"): string {
  const date = parse(value);
  return date ? DATE.format(date) : fallback;
}

export function formatDateTime(value: string | null | undefined, fallback = "—"): string {
  const date = parse(value);
  return date ? DATE_TIME.format(date) : fallback;
}

/** "5 minutes ago", "yesterday"; a plain date once it is more than a week old. */
export function formatRelative(value: string | null | undefined, fallback = "—", now = Date.now()): string {
  const date = parse(value);
  if (!date) return fallback;
  const seconds = Math.round((date.getTime() - now) / 1000);
  const distance = Math.abs(seconds);
  if (distance < 45) return "just now";
  if (distance < 3600) return RELATIVE.format(Math.round(seconds / 60), "minute");
  if (distance < 86_400) return RELATIVE.format(Math.round(seconds / 3600), "hour");
  if (distance < 7 * 86_400) return RELATIVE.format(Math.round(seconds / 86_400), "day");
  return DATE.format(date);
}

export function formatNumber(value: number): string {
  return NUMBER.format(value);
}

/** 1,284 stays as it is; 12,900 becomes 12.9K. */
export function formatCompact(value: number): string {
  return Math.abs(value) < 10_000 ? NUMBER.format(value) : COMPACT.format(value);
}

export function formatUsd(value: number, compact = false): string {
  return `$${compact ? formatCompact(value) : NUMBER.format(value)}`;
}

export function formatDuration(totalSeconds: number): string {
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = Math.floor(totalSeconds % 60);
  return minutes ? `${minutes}m ${String(seconds).padStart(2, "0")}s` : `${seconds}s`;
}

export function plural(count: number, one: string, many = `${one}s`): string {
  return `${formatNumber(count)} ${count === 1 ? one : many}`;
}

/** "review_decision" -> "Review decision" */
export function humanize(value: string): string {
  const words = value.replace(/[_-]+/g, " ").trim();
  return words ? words.charAt(0).toUpperCase() + words.slice(1) : "";
}

export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  const first = parts[0]?.charAt(0) ?? "";
  const last = parts.length > 1 ? (parts[parts.length - 1]?.charAt(0) ?? "") : "";
  return (first + last).toUpperCase() || "?";
}

export const STATUS_LABEL: Record<SubmissionStatus, string> = {
  analyzing: "Analyzing",
  pending: "Awaiting review",
  in_review: "In review",
  approved: "Approved",
  rejected: "Rejected",
  escalated: "Escalated",
  failed: "Analysis failed",
};

export const SEVERITY_LABEL: Record<Severity, string> = {
  high: "High",
  medium: "Medium",
  low: "Low",
  pass: "Pass",
};

export const RISK_LABEL: Record<Severity, string> = {
  high: "High risk",
  medium: "Medium risk",
  low: "Low risk",
  pass: "No issues",
};

export const PRIORITY_LABEL: Record<Priority, string> = { normal: "Normal", high: "High", urgent: "Urgent" };

export const DECISION_LABEL: Record<Decision, string> = {
  approved: "Approved",
  rejected: "Rejected",
  escalated: "Escalated",
  in_review: "Marked in review",
};

export const ROLE_LABEL: Record<Role, string> = {
  submitter: "Submitter",
  compliance: "Compliance",
  legal: "Legal",
  admin: "Administrator",
};

export const TIER_LABEL: Record<Tier, string> = {
  no_fee: "No annual fee",
  mid_fee: "Mid fee",
  premium: "Premium",
  super_premium: "Super premium",
};

export const CHANNELS = ["email", "web", "print", "in-branch", "mobile", "call-center", "general"] as const;

export const CHANNEL_LABEL: Record<string, string> = {
  email: "Email",
  web: "Web",
  print: "Print",
  "in-branch": "In branch",
  mobile: "Mobile",
  "call-center": "Call center",
  general: "General",
};
