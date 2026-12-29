import { Link, useNavigate } from "react-router-dom";

import { PriorityText, RiskText, StatusText } from "@/components/status";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import type { FindingCounts, SubmissionSummary } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { CHANNEL_LABEL, formatDateTime, formatRelative, humanize } from "@/lib/format";

interface Props {
  rows: SubmissionSummary[];
  /** Hide the "Submitted by" column when every row is the reader's own. */
  showSubmitter?: boolean;
  /** Read out as the table's name: "Documents waiting for review". */
  caption: string;
}

const COUNT_TONE = {
  high: "bg-danger-50 text-danger-700",
  medium: "bg-warning-50 text-warning-700",
  low: "bg-info-50 text-info-700",
} as const;

/** The open findings of one document as small counts, most serious first. */
export function OpenCounts({ counts, conflicts = 0 }: { counts: FindingCounts | undefined; conflicts?: number }) {
  const levels = (["high", "medium", "low"] as const).filter((level) => (counts?.[level] ?? 0) > 0);
  if (levels.length === 0 && conflicts === 0) return <span className="text-ink-3">None open</span>;
  return (
    <span className="inline-flex gap-1">
      {levels.map((level) => (
        <span key={level} className={cn("tabular inline-flex h-5 items-center px-1.5 font-mono text-2xs font-medium whitespace-nowrap", COUNT_TONE[level])}>
          {counts![level]} {level}
        </span>
      ))}
      {conflicts > 0 && (
        <span className="tabular inline-flex h-5 items-center bg-neutral-100 px-1.5 font-mono text-2xs font-medium whitespace-nowrap text-ink-2">
          {conflicts} {conflicts === 1 ? "contradiction" : "contradictions"}
        </span>
      )}
    </span>
  );
}

/** The one table used wherever submissions are listed. Clicking a row opens the document. */
export function SubmissionsTable({ rows, showSubmitter = true, caption }: Props) {
  const navigate = useNavigate();
  return (
    <Table>
      <caption className="sr-only">{caption}</caption>
      <THead>
        <tr>
          <Th>Document</Th>
          <Th className="hidden @6xl:table-cell">Product</Th>
          <Th className="hidden @4xl:table-cell">Channel</Th>
          {showSubmitter && <Th className="hidden @4xl:table-cell">Submitted by</Th>}
          <Th className="hidden @2xl:table-cell">Submitted</Th>
          <Th>Risk</Th>
          <Th className="hidden @5xl:table-cell">Open findings</Th>
          <Th>Status</Th>
        </tr>
      </THead>
      <tbody>
        {rows.map((row) => (
          <Tr
            key={row.id}
            className="cursor-pointer"
            onClick={(event) => {
              // Let real links and text selection behave normally.
              if ((event.target as HTMLElement).closest("a") || window.getSelection()?.toString()) return;
              navigate(`/submissions/${row.id}`);
            }}
          >
            <Td className="max-w-0 min-w-56">
              <span className="flex items-baseline gap-2">
                <Link to={`/submissions/${row.id}`} className="min-w-0 truncate font-semibold text-ink hover:underline">
                  {row.title}
                </Link>
                <PriorityText priority={row.priority} className="shrink-0 text-xs" />
              </span>
            </Td>
            <Td className="hidden max-w-40 truncate @6xl:table-cell">{row.product !== "general" ? row.product : <span className="text-ink-3">—</span>}</Td>
            <Td className="hidden whitespace-nowrap @4xl:table-cell">{CHANNEL_LABEL[row.channel] ?? humanize(row.channel)}</Td>
            {showSubmitter && <Td className="hidden whitespace-nowrap @4xl:table-cell">{row.submitter_name ?? "Unknown"}</Td>}
            <Td className="hidden whitespace-nowrap @2xl:table-cell">
              <time dateTime={row.submitted_at} title={formatDateTime(row.submitted_at)}>
                {formatRelative(row.submitted_at)}
              </time>
            </Td>
            <Td>
              <RiskText risk={row.overall_risk} />
            </Td>
            <Td className="hidden whitespace-nowrap @5xl:table-cell">
              {row.overall_risk ? <OpenCounts counts={row.finding_counts} conflicts={row.conflict_count} /> : <span className="text-ink-3">—</span>}
            </Td>
            <Td>
              <StatusText status={row.status} />
            </Td>
          </Tr>
        ))}
      </tbody>
    </Table>
  );
}
