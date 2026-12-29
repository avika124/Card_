import { Link, useNavigate } from "react-router-dom";

import { PriorityText, RiskText, StatusText } from "@/components/status";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import type { SubmissionSummary } from "@/lib/api/types";
import { CHANNEL_LABEL, formatDateTime, formatRelative } from "@/lib/format";

import { findingCountsText } from "./logic";

interface Props {
  rows: SubmissionSummary[];
  /** Hide the "Submitted by" column when every row is the reader's own. */
  showSubmitter?: boolean;
  /** Read out as the table's name: "Documents waiting for review". */
  caption: string;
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
          {showSubmitter && <Th className="hidden @4xl:table-cell">Submitted by</Th>}
          <Th className="hidden @3xl:table-cell">Submitted</Th>
          <Th>Risk</Th>
          <Th className="hidden @5xl:table-cell">Open findings</Th>
          <Th>Status</Th>
        </tr>
      </THead>
      <tbody>
        {rows.map((row) => (
          <Tr
            key={row.id}
            className="cursor-pointer transition-colors hover:bg-surface"
            onClick={(event) => {
              // Let real links and text selection behave normally.
              if ((event.target as HTMLElement).closest("a") || window.getSelection()?.toString()) return;
              navigate(`/submissions/${row.id}`);
            }}
          >
            <Td className="max-w-0 min-w-56 py-3.5">
              <Link to={`/submissions/${row.id}`} className="block truncate rounded-sm text-base font-medium text-ink hover:underline">
                {row.title}
              </Link>
              <p className="mt-0.5 truncate text-13 text-ink-3">
                {[row.product !== "general" && row.product, CHANNEL_LABEL[row.channel] ?? row.channel].filter(Boolean).join(" · ")}
                {(row.priority === "urgent" || row.priority === "high") && " · "}
                <PriorityText priority={row.priority} />
              </p>
            </Td>
            {showSubmitter && <Td className="hidden whitespace-nowrap @4xl:table-cell">{row.submitter_name ?? "Unknown"}</Td>}
            <Td className="hidden whitespace-nowrap @3xl:table-cell">
              <time dateTime={row.submitted_at} title={formatDateTime(row.submitted_at)}>
                {formatRelative(row.submitted_at)}
              </time>
            </Td>
            <Td>
              <RiskText risk={row.overall_risk} />
            </Td>
            <Td className="hidden whitespace-nowrap @5xl:table-cell">
              {row.overall_risk ? findingCountsText(row.finding_counts) || <span className="text-ink-3">None open</span> : <span className="text-ink-3">—</span>}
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
