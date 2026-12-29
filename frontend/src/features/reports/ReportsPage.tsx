import { ChartColumn, Download } from "lucide-react";
import { useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { EmptyState, ErrorState, PageLoading } from "@/components/ui/feedback";
import { SegmentedBar, StatTile, type Part } from "@/components/ui/figures";
import { Page, PageHeader } from "@/components/ui/layout";
import { Tooltip } from "@/components/ui/menu";
import { toast } from "@/components/ui/toast";
import { useAnalytics } from "@/features/submissions/api";
import { api } from "@/lib/api/client";
import type { SubmissionStatus } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatNumber } from "@/lib/format";

import { issuesByRegulation, LEVELS } from "./logic";

function IssuesChart({ rows }: { rows: ReturnType<typeof issuesByRegulation> }) {
  const max = Math.max(1, ...rows.map((row) => row.total));
  return (
    <div>
      <ul className="mb-4 flex flex-wrap gap-x-4 gap-y-1" aria-label="Severity key">
        {LEVELS.map((level) => (
          <li key={level.key} className="inline-flex items-center gap-1.5 text-13 text-ink-2">
            <span className={cn("size-2.5 rounded-full", level.fill)} aria-hidden />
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
              className="col-span-2 flex h-2 gap-0.5"
              role="img"
              aria-label={`${row.regulation}: ${LEVELS.filter((level) => row.counts[level.key]).map((level) => `${row.counts[level.key]} ${level.label.toLowerCase()}`).join(", ")}`}
            >
              {LEVELS.filter((level) => row.counts[level.key] > 0).map((level) => (
                <Tooltip key={level.key} label={`${row.regulation} · ${level.label}: ${row.counts[level.key]}`}>
                  <div className={cn("h-full min-w-1.5 rounded-sm", level.fill)} style={{ width: `${(row.counts[level.key] / max) * 100}%` }} />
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
    { key: "open", label: "Waiting for review", value: count("pending") + count("in_review"), tone: "brand" },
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

  return (
    <Page>
      <PageHeader title="Reports" description="How much is being reviewed, how it is decided, and where the issues are." />
      {data.total_submissions === 0 ? (
        <Card>
          <EmptyState icon={ChartColumn} title="Nothing to report yet" description="Figures appear here once documents have been submitted." />
        </Card>
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <StatTile label="Submissions" value={data.total_submissions} to="/submissions" />
            <StatTile label="Waiting for review" value={data.pending} to="/queue" />
            <StatTile
              label="Approved, of those decided"
              value={decided ? `${Math.round((count("approved") / decided) * 100)}%` : "—"}
              note={decided ? `${count("approved")} of ${decided} decided` : "No decisions yet"}
            />
            <StatTile label="Contradictions found" value={data.total_conflicts} note="With earlier company communications" />
          </div>

          <div className="grid items-start gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader title="Submissions by status" description={`${formatNumber(data.total_submissions)} in total.`} />
              <CardBody>
                <SegmentedBar label="Submissions by status" parts={parts} />
              </CardBody>
            </Card>
            <Card>
              <CardHeader title="Issues by regulation" description="Findings raised across all submissions, by severity." />
              <CardBody>
                {issues.length === 0 ? <p className="text-sm text-ink-3">No issues have been raised.</p> : <IssuesChart rows={issues} />}
              </CardBody>
            </Card>
          </div>

          <Card>
            <CardHeader title="Export" description="Download the underlying records as JSON files, for your own analysis or for an examiner." />
            <CardBody className="flex flex-wrap gap-2">
              {EXPORTS.map((item) => (
                <Button key={item.path} onClick={() => download(item)} loading={exporting === item.path} disabled={exporting !== null && exporting !== item.path}>
                  {exporting !== item.path && <Download />}
                  {item.label}
                </Button>
              ))}
            </CardBody>
          </Card>
        </div>
      )}
    </Page>
  );
}
