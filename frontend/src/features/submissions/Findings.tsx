import { BookOpenText, CircleCheck, Lightbulb, Quote, ShieldCheck } from "lucide-react";
import { useMemo, useState } from "react";

import { SeverityChip } from "@/components/status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FilterTabs } from "@/components/ui/controls";
import { ConfirmDialog } from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/feedback";
import { toast } from "@/components/ui/toast";
import type { Conflict, Finding, RegulationCatalog, Severity } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { humanize, plural } from "@/lib/format";

import { useMarkFalsePositive } from "./api";

const EDGE: Record<Severity, string> = {
  high: "border-l-danger-500",
  medium: "border-l-warning-500",
  low: "border-l-info-500",
  pass: "border-l-success-500",
};

const ORDER: Record<Severity, number> = { high: 0, medium: 1, low: 2, pass: 3 };

function Detail({ icon: Icon, label, children }: { icon: typeof Quote; label: string; children: React.ReactNode }) {
  return (
    <div className="flex gap-3">
      <Icon className="mt-0.5 size-4 shrink-0 text-ink-3" aria-hidden />
      <div className="min-w-0">
        <p className="text-xs font-medium tracking-wide text-ink-3 uppercase">{label}</p>
        <div className="mt-0.5 text-sm text-ink-2">{children}</div>
      </div>
    </div>
  );
}

interface FindingsProps {
  submissionId: string;
  findings: Finding[];
  regulations: RegulationCatalog | undefined;
  /** Reviewers can set a finding aside as a false positive. */
  canReview: boolean;
}

type Level = "all" | "high" | "medium" | "low" | "pass";

export function FindingsList({ submissionId, findings, regulations, canReview }: FindingsProps) {
  const [level, setLevel] = useState<Level>("all");
  const [confirming, setConfirming] = useState<Finding | null>(null);
  const flag = useMarkFalsePositive(submissionId);

  const sorted = useMemo(
    () =>
      [...findings].sort(
        (a, b) => Number(a.is_false_positive) - Number(b.is_false_positive) || ORDER[a.severity] - ORDER[b.severity],
      ),
    [findings],
  );
  const active = findings.filter((finding) => !finding.is_false_positive);
  const count = (name: Level) => (name === "all" ? findings.length : active.filter((finding) => finding.severity === name).length);
  const shown = level === "all" ? sorted : sorted.filter((finding) => finding.severity === level && !finding.is_false_positive);
  const levels = (["all", "high", "medium", "low", "pass"] as const).filter((name) => name === "all" || count(name) > 0);

  if (findings.length === 0) {
    return (
      <EmptyState
        icon={ShieldCheck}
        title="No findings"
        description="The analysis did not raise anything against the selected regulations. A reviewer should still read the document."
      />
    );
  }

  return (
    <div>
      {levels.length > 2 && (
        <FilterTabs
          label="Filter findings by severity"
          value={level}
          onChange={setLevel}
          className="mb-4"
          options={levels.map((name) => ({
            value: name,
            label: name === "all" ? "All" : name === "pass" ? "Passed" : humanize(name),
            count: count(name),
          }))}
        />
      )}
      <ul className="space-y-3">
        {shown.map((finding) => (
          <li
            key={finding.id}
            className={cn(
              "rounded-lg border border-l-4 border-line bg-surface p-4 sm:p-5",
              finding.is_false_positive ? "border-l-neutral-200 bg-neutral-50" : EDGE[finding.severity],
            )}
          >
            <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
              <div className="min-w-0 flex-1 basis-64">
                <div className="flex flex-wrap items-center gap-2">
                  {finding.is_false_positive ? <Badge tone="neutral">Set aside as false positive</Badge> : <SeverityChip severity={finding.severity} />}
                  <Badge tone="neutral">{regulations?.[finding.regulation]?.label ?? finding.regulation.toUpperCase()}</Badge>
                </div>
                <h3 className={cn("mt-2 text-base font-semibold", finding.is_false_positive ? "text-ink-3 line-through" : "text-ink")}>
                  {finding.issue}
                </h3>
              </div>
              {canReview && !finding.is_false_positive && finding.severity !== "pass" && (
                <Button size="sm" variant="ghost" onClick={() => setConfirming(finding)}>
                  Not an issue
                </Button>
              )}
            </div>
            {!finding.is_false_positive && (
              <>
                {finding.detail && <p className="mt-2 text-sm leading-relaxed text-ink-2">{finding.detail}</p>}
                <div className="mt-4 space-y-3">
                  {finding.excerpt && (
                    <Detail icon={Quote} label="Wording in the document">
                      <q className="italic">{finding.excerpt}</q>
                    </Detail>
                  )}
                  {finding.regulatory_citation && (
                    <Detail icon={BookOpenText} label="Rule">
                      {finding.regulatory_citation}
                    </Detail>
                  )}
                  {finding.recommendation && finding.severity !== "pass" && (
                    <Detail icon={Lightbulb} label="Suggested fix">
                      {finding.recommendation}
                    </Detail>
                  )}
                </div>
              </>
            )}
          </li>
        ))}
      </ul>
      <ConfirmDialog
        open={confirming !== null}
        onOpenChange={(open) => !open && setConfirming(null)}
        title="Set this finding aside?"
        description={
          <>
            <span className="font-medium text-ink">{confirming?.issue}</span> will be marked as a false positive and no
            longer count towards the document&apos;s risk. This is recorded in the audit log and cannot be undone here.
          </>
        }
        confirmLabel="Set aside"
        loading={flag.isPending}
        onConfirm={() => {
          if (!confirming) return;
          flag.mutate(
            { kind: "findings", itemId: confirming.id },
            {
              onSuccess: () => {
                toast.success("Finding set aside");
                setConfirming(null);
              },
              onError: (error) => toast.error("Could not update the finding", error.message),
            },
          );
        }}
      />
      <p className="mt-4 text-13 text-ink-3" aria-live="polite">
        Showing {plural(shown.length, "finding")}
        {findings.length - active.length > 0 && `, ${findings.length - active.length} set aside`}.
      </p>
    </div>
  );
}

interface ConflictsProps {
  submissionId: string;
  conflicts: Conflict[];
  /** Whether the comparison was requested for this document at all. */
  requested: boolean;
  canReview: boolean;
}

export function ConflictsList({ submissionId, conflicts, requested, canReview }: ConflictsProps) {
  const [confirming, setConfirming] = useState<Conflict | null>(null);
  const flag = useMarkFalsePositive(submissionId);

  if (!requested) {
    return (
      <EmptyState
        icon={CircleCheck}
        title="Not compared with earlier communications"
        description="This document was submitted without the comparison. Submit it again with that option switched on to check it against Company memory."
      />
    );
  }
  if (conflicts.length === 0) {
    return (
      <EmptyState
        icon={CircleCheck}
        title="No contradictions found"
        description="Nothing in this document contradicts the earlier communications stored in Company memory."
      />
    );
  }

  return (
    <>
      <ul className="space-y-3">
        {conflicts.map((conflict) => (
          <li
            key={conflict.id}
            className={cn(
              "rounded-lg border border-l-4 border-line bg-surface p-4 sm:p-5",
              conflict.is_false_positive ? "border-l-neutral-200 bg-neutral-50" : EDGE[conflict.severity],
            )}
          >
            <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
              <div className="min-w-0 flex-1 basis-64">
                <div className="flex flex-wrap items-center gap-2">
                  {conflict.is_false_positive ? <Badge tone="neutral">Set aside as false positive</Badge> : <SeverityChip severity={conflict.severity} />}
                  {conflict.category && <Badge tone="neutral">{humanize(conflict.category)}</Badge>}
                </div>
                <h3 className={cn("mt-2 text-base font-semibold", conflict.is_false_positive ? "text-ink-3 line-through" : "text-ink")}>
                  {conflict.title}
                </h3>
              </div>
              {canReview && !conflict.is_false_positive && (
                <Button size="sm" variant="ghost" onClick={() => setConfirming(conflict)}>
                  Not a conflict
                </Button>
              )}
            </div>
            {!conflict.is_false_positive && (
              <>
                <div className="mt-4 grid gap-3 md:grid-cols-2">
                  <div className="rounded-md border border-line bg-neutral-50 p-3">
                    <p className="text-xs font-medium tracking-wide text-ink-3 uppercase">This document says</p>
                    <p className="mt-1 text-sm text-ink">{conflict.new_doc_says}</p>
                  </div>
                  <div className="rounded-md border border-line bg-neutral-50 p-3">
                    <p className="text-xs font-medium tracking-wide text-ink-3 uppercase">
                      Earlier communication said
                    </p>
                    <p className="mt-1 text-sm text-ink">{conflict.prior_says}</p>
                    {conflict.prior_source && <p className="mt-2 text-13 text-ink-3">Source: {conflict.prior_source}</p>}
                  </div>
                </div>
                {conflict.explanation && <p className="mt-3 text-sm leading-relaxed text-ink-2">{conflict.explanation}</p>}
                {conflict.recommendation && (
                  <div className="mt-3">
                    <Detail icon={Lightbulb} label="Suggested fix">
                      {conflict.recommendation}
                    </Detail>
                  </div>
                )}
              </>
            )}
          </li>
        ))}
      </ul>
      <ConfirmDialog
        open={confirming !== null}
        onOpenChange={(open) => !open && setConfirming(null)}
        title="Set this conflict aside?"
        description={
          <>
            <span className="font-medium text-ink">{confirming?.title}</span> will be marked as a false positive. This is
            recorded in the audit log and cannot be undone here.
          </>
        }
        confirmLabel="Set aside"
        loading={flag.isPending}
        onConfirm={() => {
          if (!confirming) return;
          flag.mutate(
            { kind: "conflicts", itemId: confirming.id },
            {
              onSuccess: () => {
                toast.success("Conflict set aside");
                setConfirming(null);
              },
              onError: (error) => toast.error("Could not update the conflict", error.message),
            },
          );
        }}
      />
    </>
  );
}
