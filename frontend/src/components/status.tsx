/** State labels used across the product. One place decides the word, the colour and the icon. */
import {
  CircleAlert,
  CircleCheck,
  CircleX,
  Eye,
  FileWarning,
  Flag,
  Hourglass,
  Info,
  LoaderCircle,
  Minus,
  TriangleAlert,
  type LucideIcon,
} from "lucide-react";

import { Badge, type Tone } from "@/components/ui/badge";
import type { FindingCounts, Priority, Severity, SubmissionStatus } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { PRIORITY_LABEL, RISK_LABEL, SEVERITY_LABEL, STATUS_LABEL } from "@/lib/format";

const STATUS: Record<SubmissionStatus, { tone: Tone; icon: LucideIcon }> = {
  analyzing: { tone: "info", icon: LoaderCircle },
  pending: { tone: "neutral", icon: Hourglass },
  in_review: { tone: "info", icon: Eye },
  approved: { tone: "success", icon: CircleCheck },
  rejected: { tone: "danger", icon: CircleX },
  escalated: { tone: "warning", icon: TriangleAlert },
  failed: { tone: "neutral", icon: FileWarning },
};

export function StatusChip({ status }: { status: SubmissionStatus }) {
  const { tone, icon } = STATUS[status] ?? STATUS.pending;
  return (
    <Badge tone={tone} icon={icon} className={status === "analyzing" ? "[&_svg]:animate-spin" : undefined}>
      {STATUS_LABEL[status] ?? status}
    </Badge>
  );
}

const SEVERITY: Record<Severity, { tone: Tone; icon: LucideIcon }> = {
  high: { tone: "danger", icon: CircleAlert },
  medium: { tone: "warning", icon: TriangleAlert },
  low: { tone: "info", icon: Info },
  pass: { tone: "success", icon: CircleCheck },
};

export function SeverityChip({ severity }: { severity: Severity }) {
  const { tone, icon } = SEVERITY[severity] ?? SEVERITY.low;
  return (
    <Badge tone={tone} icon={icon}>
      {SEVERITY_LABEL[severity] ?? severity}
    </Badge>
  );
}

/** The overall risk of a document. null means it was never assessed. */
export function RiskChip({ risk }: { risk: Severity | null | undefined }) {
  if (!risk) {
    return (
      <Badge tone="neutral" icon={Minus}>
        Not assessed
      </Badge>
    );
  }
  const { tone, icon } = SEVERITY[risk];
  return (
    <Badge tone={tone} icon={icon}>
      {RISK_LABEL[risk]}
    </Badge>
  );
}

/** Shown only when a submission is more urgent than normal. */
export function PriorityChip({ priority }: { priority: Priority }) {
  if (priority !== "urgent" && priority !== "high") return null;
  return (
    <Badge tone={priority === "urgent" ? "danger" : "warning"} icon={Flag}>
      {PRIORITY_LABEL[priority]} priority
    </Badge>
  );
}

const DOT: Record<"high" | "medium" | "low", string> = {
  high: "bg-danger-500",
  medium: "bg-warning-500",
  low: "bg-info-500",
};

/** "2 high · 1 medium": the open findings of a document, in words with a colour key. */
export function FindingCountsLine({ counts, className }: { counts: FindingCounts | undefined; className?: string }) {
  if (!counts) return null;
  const levels = (["high", "medium", "low"] as const).filter((level) => counts[level] > 0);
  if (levels.length === 0) return <span className={cn("text-13 text-ink-3", className)}>None open</span>;
  return (
    <span className={cn("inline-flex flex-wrap items-center gap-x-3 gap-y-1 text-13 text-ink-2", className)}>
      {levels.map((level) => (
        <span key={level} className="inline-flex items-center gap-1.5 whitespace-nowrap">
          <span className={cn("size-2 rounded-full", DOT[level])} aria-hidden />
          <span className="tabular">
            {counts[level]} {level}
          </span>
        </span>
      ))}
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
