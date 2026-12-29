/** State labels used across the product. One place decides the word and its colour. */
import type { Priority, Severity, SubmissionStatus } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { PRIORITY_LABEL, RISK_LABEL, STATUS_LABEL } from "@/lib/format";

/** Shown only when a submission is more urgent than normal. */
export function PriorityText({ priority, className }: { priority: Priority; className?: string }) {
  if (priority !== "urgent" && priority !== "high") return null;
  return (
    <span className={cn("font-medium whitespace-nowrap", priority === "urgent" ? "text-danger-700" : "text-warning-700", className)}>
      {priority === "urgent" ? "Urgent" : `${PRIORITY_LABEL[priority]} priority`}
    </span>
  );
}

const RISK_INK: Record<Severity, string> = {
  high: "text-danger-700",
  medium: "text-warning-700",
  low: "text-info-700",
  pass: "text-success-700",
};
const RISK_MARK: Record<Severity, string> = {
  high: "bg-danger-500",
  medium: "bg-warning-500",
  low: "bg-info-500",
  pass: "bg-success-500",
};

/** The overall risk in words, with a small colour mark. For lists, where a chip on every row is noise. */
export function RiskText({ risk, className }: { risk: Severity | null | undefined; className?: string }) {
  if (!risk) return <span className={cn("text-ink-3", className)}>Not assessed</span>;
  return (
    <span className={cn("inline-flex items-center gap-1.5 font-medium whitespace-nowrap", RISK_INK[risk], className)}>
      <span className={cn("size-2 shrink-0", RISK_MARK[risk])} aria-hidden />
      {RISK_LABEL[risk]}
    </span>
  );
}

const STATUS_INK: Partial<Record<SubmissionStatus, string>> = {
  approved: "text-success-700",
  rejected: "text-danger-700",
  escalated: "text-warning-700",
};

/** The status as a plain word. Only a decision is coloured. */
export function StatusText({ status, className }: { status: SubmissionStatus; className?: string }) {
  return <span className={cn("font-medium whitespace-nowrap", STATUS_INK[status] ?? "text-ink-2", className)}>{STATUS_LABEL[status] ?? status}</span>;
}

const SEVERITY_WORD: Record<Severity, string> = { high: "High", medium: "Medium", low: "Low", pass: "Passed" };

/** The severity of one finding as a coloured word. */
export function SeverityText({ severity, className }: { severity: Severity; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 font-semibold whitespace-nowrap", RISK_INK[severity], className)}>
      <span className={cn("size-2 shrink-0", RISK_MARK[severity])} aria-hidden />
      {SEVERITY_WORD[severity]}
    </span>
  );
}
