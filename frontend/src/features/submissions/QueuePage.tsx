import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { PriorityText } from "@/components/status";
import { SearchInput } from "@/components/ui/controls";
import { EmptyState, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import type { Decision, Severity, SubmissionSummary } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { CHANNEL_LABEL, formatDateTime, formatRelative, humanize, plural, RISK_LABEL } from "@/lib/format";

import { useSubmissions } from "./api";
import { byUrgency, findingCountsText } from "./logic";
import { Workbench } from "./Workbench";

const RISK_MARK: Record<Severity, string> = { high: "bg-danger-600", medium: "bg-warning-500", low: "bg-info-500", pass: "bg-success-500" };

/** Wide enough for the queue to sit beside the document. */
const WIDE = "(min-width: 80rem)";

function useWide(): boolean {
  const [wide, setWide] = useState(() => window.matchMedia?.(WIDE).matches ?? false);
  useEffect(() => {
    const query = window.matchMedia?.(WIDE);
    if (!query) return;
    const update = () => setWide(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  return wide;
}

function QueueRow({ row, current }: { row: SubmissionSummary; current: boolean }) {
  const risk = row.overall_risk;
  const open = findingCountsText(row.finding_counts);
  return (
    <li>
      <Link
        to={`/queue/${row.id}`}
        aria-current={current ? "true" : undefined}
        className={cn(
          "flex gap-2.5 border-b border-line px-3 py-2 -outline-offset-2",
          current ? "bg-brand-50 shadow-[inset_3px_0_0_var(--color-brand-600)]" : "hover:bg-sunken",
        )}
      >
        <span className={cn("mt-1 size-2 shrink-0", risk ? RISK_MARK[risk] : "border border-line-strong")} aria-hidden />
        <span className="min-w-0 flex-1">
          <span className="flex items-baseline gap-2">
            <span className="min-w-0 flex-1 truncate text-sm font-semibold text-ink">{row.title}</span>
            <time dateTime={row.submitted_at} title={formatDateTime(row.submitted_at)} className="shrink-0 font-mono text-2xs text-ink-3">
              {formatRelative(row.submitted_at)}
            </time>
          </span>
          <span className="mt-0.5 block truncate text-xs text-ink-3">
            {[CHANNEL_LABEL[row.channel] ?? humanize(row.channel), row.submitter_name ?? "Unknown"].join(" · ")}
          </span>
          <span className="mt-0.5 block truncate text-xs text-ink-2">
            {risk ? `${RISK_LABEL[risk]}${open ? `: ${open}` : ""}` : "Not assessed"}
            {row.status === "in_review" && " · In review"}
            {(row.priority === "urgent" || row.priority === "high") && " · "}
            <PriorityText priority={row.priority} />
          </span>
        </span>
      </Link>
    </li>
  );
}

/** The review queue: the documents waiting on the left, the chosen one open beside them. */
export default function QueuePage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const wide = useWide();
  const submissions = useSubmissions();
  const [search, setSearch] = useState("");

  const waiting = useMemo(
    () => (submissions.data ?? []).filter((row) => row.status === "pending" || row.status === "in_review").sort(byUrgency),
    [submissions.data],
  );
  const needle = search.trim().toLowerCase();
  const shown = needle ? waiting.filter((row) => [row.title, row.product, row.submitter_name ?? ""].some((text) => text.toLowerCase().includes(needle))) : waiting;

  // With room for both, the first document opens straight away.
  const first = waiting[0]?.id;
  useEffect(() => {
    if (wide && !id && first) navigate(`/queue/${first}`, { replace: true });
  }, [wide, id, first, navigate]);

  /** After a decision the document leaves the queue: go on to the one after it. */
  function onDecided(decision: Decision) {
    if (decision === "in_review" || !id) return;
    const at = waiting.findIndex((row) => row.id === id);
    const next = waiting[at + 1] ?? waiting[at - 1];
    navigate(next && next.id !== id ? `/queue/${next.id}` : "/queue", { replace: true });
  }

  const Heading = id ? "h2" : "h1";

  return (
    <div className="flex h-[calc(100dvh-2.75rem)] min-h-96">
      <div className={cn("w-full shrink-0 flex-col border-line bg-surface xl:flex xl:w-[19rem] xl:border-r", id ? "hidden" : "flex")}>
        <div className="shrink-0 border-b border-line px-3 py-2">
          <div className="flex items-baseline justify-between gap-3">
            <Heading className="text-base font-semibold text-ink">Review queue</Heading>
            <p className="text-xs text-ink-3" aria-live="polite">
              {submissions.isSuccess ? `${plural(shown.length, "document")} waiting` : " "}
            </p>
          </div>
          <SearchInput value={search} onChange={setSearch} label="Search the queue" placeholder="Search title, product or person" className="mt-2" />
          <p className="mt-1.5 text-2xs text-ink-3">Most urgent first, then longest waiting.</p>
        </div>
        <nav aria-label="Documents waiting for review" className="min-h-0 flex-1 overflow-y-auto">
          {submissions.isPending ? (
            <SkeletonRows />
          ) : submissions.isError ? (
            <ErrorState what="the review queue" error={submissions.error} onRetry={() => submissions.refetch()} className="px-3" />
          ) : waiting.length === 0 ? (
            <EmptyState title="The queue is clear" description="Nothing is waiting for review. New submissions will appear here." className="px-3" />
          ) : shown.length === 0 ? (
            <EmptyState title="Nothing matches that search" description="Try a different word, or clear the search." className="px-3" />
          ) : (
            <ul>
              {shown.map((row) => (
                <QueueRow key={row.id} row={row} current={row.id === id} />
              ))}
            </ul>
          )}
        </nav>
      </div>

      <div className={cn("min-w-0 flex-1", !id && "hidden xl:block")}>
        {id ? (
          <Workbench key={id} id={id} back={{ to: "/queue", label: "Review queue", className: "xl:hidden" }} onDecided={onDecided} />
        ) : (
          submissions.isSuccess && waiting.length > 0 && <p className="p-6 text-sm text-ink-3">Choose a document from the queue to review it.</p>
        )}
      </div>
    </div>
  );
}
