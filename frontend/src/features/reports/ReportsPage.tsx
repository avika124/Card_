import { useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, PageLoading } from "@/components/ui/feedback";
import { SegmentedBar, type Part } from "@/components/ui/figures";
import { Page, PageHeader } from "@/components/ui/layout";
import { Tooltip } from "@/components/ui/menu";
import { Section, SectionBody, SectionHeader, textLink } from "@/components/ui/section";
import { toast } from "@/components/ui/toast";
import { useAnalytics } from "@/features/submissions/api";
import { api } from "@/lib/api/client";
import type { SubmissionStatus } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatNumber, plural } from "@/lib/format";

import { issuesByRegulation, LEVELS } from "./logic";

function IssuesChart({ rows }: { rows: ReturnType<typeof issuesByRegulation> }) {
  const max = Math.max(1, ...rows.map((row) => row.total));
  return (
    <div>
      <ul className="mb-4 flex flex-wrap gap-x-4 gap-y-1" aria-label="Severity key">
        {LEVELS.map((level) => (
          <li key={level.key} className="inline-flex items-center gap-1.5 text-13 text-ink-2">
            <span className={cn("size-2 shrink-0", level.fill)} aria-hidden />
            {level.label}
          </li>
        ))}
      </ul>
      <ul className="space-y-3.5">
        {rows.map((row) => (
          <li key={row.regulation} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1.5">
            <span className="truncate text-sm text-ink-2">{row.regulation}</span>
            <span className="tabular text-sm font-medium text-ink">{formatNumber(row.total)}</span>
            <div
              className="col-span-2 flex h-2.5 gap-0.5"
              role="img"
              aria-label={`${row.regulation}: ${LEVELS.filter((level) => row.counts[level.key]).map((level) => `${row.counts[level.key]} ${level.label.toLowerCase()}`).join(", ")}`}
            >
              {LEVELS.filter((level) => row.counts[level.key] > 0).map((level) => (
                <Tooltip key={level.key} label={`${row.regulation} · ${level.label}: ${row.counts[level.key]}`}>
                  <div className={cn("h-full min-w-1.5", level.fill)} style={{ width: `${(row.counts[level.key] / max) * 100}%` }} />
                </Tooltip>
              ))}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

const EXPORTS = [
  { label: "Submissions", path: "/analytics/export/submissions", file: "complyline-submissions.json" },
  { label: "Report figures", path: "/analytics", file: "complyline-report.json" },
  { label: "Audit log", path: "/analytics/export/audit-log", file: "complyline-audit-log.json" },
];

export default function ReportsPage() {
  const analytics = useAnalytics();
  const [exporting, setExporting] = useState<string | null>(null);
  const issues = useMemo(() => issuesByRegulation(analytics.data?.top_regulations ?? []), [analytics.data]);

  if (analytics.isPending) return <PageLoading />;
  if (analytics.isError) return <ErrorState what="the reports" error={analytics.error} onRetry={() => analytics.refetch()} className="py-24" />;

  const data = analytics.data;
  const count = (status: SubmissionStatus) => data.by_status[status] ?? 0;
  const decided = count("approved") + count("rejected") + count("escalated");
  // Open work is one part. The order keeps colours that are hard to tell apart (green and
  // red, green and amber) from sitting next to each other; checked with the palette validator.
  const parts: Part[] = [
    { key: "approved", label: "Approved", value: count("approved"), tone: "success" },
    { key: "open", label: "Waiting for review", value: count("pending") + count("in_review"), tone: "info" },
    { key: "escalated", label: "Escalated", value: count("escalated"), tone: "warning" },
    { key: "rejected", label: "Rejected", value: count("rejected"), tone: "danger" },
  ];
  const notAssessed = count("analyzing") + count("failed");
  if (notAssessed > 0) parts.push({ key: "none", label: "Not assessed (analysing or failed)", value: notAssessed, tone: "neutral" });

  async function download(item: (typeof EXPORTS)[number]) {
    setExporting(item.path);
    try {
      await api.downloadJson(item.path, item.file);
    } catch (cause) {
      toast.error(`Could not export ${item.label.toLowerCase()}`, cause instanceof Error ? cause.message : undefined);
    } finally {
      setExporting(null);
    }
  }

  const approvedShare = decided ? Math.round((count("approved") / decided) * 100) : 0;

  return (
    <Page>
      <PageHeader title="Reports" />
      {data.total_submissions === 0 ? (
        <EmptyState title="Nothing to report yet" description="Figures appear here once documents have been submitted." />
      ) : (
        <div className="space-y-10">
          <p className="max-w-3xl text-base text-ink-2">
            <Link to="/submissions" className={textLink}>
              {plural(data.total_submissions, "document")}
            </Link>{" "}
            {data.total_submissions === 1 ? "has" : "have"} been submitted.{" "}
            {data.pending > 0 ? (
              <>
                <Link to="/queue" className={textLink}>
                  {formatNumber(data.pending)}
                </Link>{" "}
                {data.pending === 1 ? "is" : "are"} waiting for review.
              </>
            ) : (
              "None is waiting for review."
            )}{" "}
            {decided > 0
              ? `Of the ${formatNumber(decided)} decided, ${formatNumber(count("approved"))} ${count("approved") === 1 ? "was" : "were"} approved (${approvedShare}%).`
              : "No decisions have been made yet."}{" "}
            {data.total_conflicts > 0
              ? `${plural(data.total_conflicts, "contradiction")} with earlier company communications ${data.total_conflicts === 1 ? "was" : "were"} found.`
              : "No contradictions with earlier company communications were found."}
          </p>

          <div className="grid items-start gap-x-12 gap-y-10 lg:grid-cols-2">
            <Section>
              <SectionHeader title="Submissions by status" />
              <SectionBody>
                <SegmentedBar label="Submissions by status" parts={parts} />
              </SectionBody>
            </Section>
            <Section>
              <SectionHeader title="Issues by regulation" description="Findings raised across all submissions, by severity." />
              <SectionBody>
                {issues.length === 0 ? <p className="text-sm text-ink-3">No issues have been raised.</p> : <IssuesChart rows={issues} />}
              </SectionBody>
            </Section>
          </div>

          <Section>
            <SectionHeader title="Export" description="The underlying records as JSON files, for your own analysis or for an examiner." />
            <SectionBody className="flex flex-wrap gap-2">
              {EXPORTS.map((item) => (
                <Button key={item.path} onClick={() => download(item)} loading={exporting === item.path} disabled={exporting !== null && exporting !== item.path}>
                  {item.label}
                </Button>
              ))}
            </SectionBody>
          </Section>
        </div>
      )}
    </Page>
  );
}
