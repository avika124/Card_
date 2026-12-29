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
  pending: { tone: "brand", icon: Hourglass },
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
