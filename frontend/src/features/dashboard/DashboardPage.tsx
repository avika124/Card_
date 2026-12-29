import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { RiskText, StatusText } from "@/components/status";
import { Button } from "@/components/ui/button";
import { ErrorState, Skeleton } from "@/components/ui/feedback";
import { Page } from "@/components/ui/layout";
import { useSubmissions } from "@/features/submissions/api";
import { byUrgency } from "@/features/submissions/logic";
import type { FindingCounts, SubmissionSummary } from "@/lib/api/types";
import { useAuth } from "@/lib/auth";
import { CHANNEL_LABEL, formatRelative, humanize, plural } from "@/lib/format";

const NONE: SubmissionSummary[] = [];
const link = "font-medium text-brand-700 underline decoration-brand-200 underline-offset-4 hover:decoration-brand-700";

/** "Freedom Unlimited · Email": what the document is for and where it will appear. */
function where(row: SubmissionSummary): string {
  const parts = [row.product === "general" ? "" : row.product, CHANNEL_LABEL[row.channel] ?? humanize(row.channel)];
  return parts.filter(Boolean).join(" · ");
}

function openFindings(counts: FindingCounts | undefined): string {
  if (!counts) return "";
  const levels = (["high", "medium", "low"] as const).filter((level) => counts[level] > 0);
  return levels.map((level) => `${counts[level]} ${level}`).join(", ");
}

function Section({ title, aside, children }: { title: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <section className="mt-10">
      <div className="flex items-baseline justify-between gap-4 border-b border-ink pb-2">
        <h2 className="font-serif text-lg font-semibold text-ink">{title}</h2>
        {aside && <div className="text-13">{aside}</div>}
      </div>
      {children}
    </section>
  );
}

/** One document in a list: the title and what it is on the left, where it stands on the right. */
function Row({ row, meta, right, note }: { row: SubmissionSummary; meta: ReactNode; right: ReactNode; note: ReactNode }) {
  return (
    <li className="border-b border-line">
      <Link
        to={`/submissions/${row.id}`}
        className="group flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 px-1 py-3.5 hover:bg-surface"
      >
        <span className="min-w-0 flex-1 basis-72">
          <span className="block truncate text-base font-medium text-ink group-hover:underline">{row.title}</span>
          <span className="mt-0.5 block text-13 text-ink-3">{meta}</span>
        </span>
        <span className="shrink-0 text-sm sm:text-right">
          <span className="block">{right}</span>
          <span className="mt-0.5 block text-13 text-ink-3">{note}</span>
        </span>
      </Link>
    </li>
  );
}

function Urgency({ row }: { row: SubmissionSummary }) {
  if (row.priority === "urgent") return <span className="font-medium text-danger-700"> · Urgent</span>;
  if (row.priority === "high") return <span className="font-medium text-warning-700"> · High priority</span>;
  return null;
}

function ReviewerDashboard({ rows }: { rows: SubmissionSummary[] }) {
  const waiting = rows.filter((row) => row.status === "pending" || row.status === "in_review").sort(byUrgency);
  const analysing = rows.filter((row) => row.status === "analyzing");
  const decided = rows
    .filter((row) => row.status === "approved" || row.status === "rejected" || row.status === "escalated")
    .sort((a, b) => (b.reviewed_at ?? "").localeCompare(a.reviewed_at ?? ""));
  const highRisk = waiting.filter((row) => row.overall_risk === "high").length;
  const oldest = waiting.reduce<string | null>((first, row) => (!first || row.submitted_at < first ? row.submitted_at : first), null);
  const shown = waiting.slice(0, 8);

  return (
    <>
      <h1 className="font-serif text-3xl font-semibold tracking-tight text-balance text-ink">
        {waiting.length === 0
          ? "Nothing is waiting for you"
          : `${plural(waiting.length, "document needs", "documents need")} your decision`}
      </h1>
      <p className="mt-2 max-w-2xl text-base text-ink-2">
        {waiting.length === 0 ? (
          "New documents appear here once they have been analysed."
        ) : (
          <>
            {highRisk > 0 ? `${highRisk} ${highRisk === 1 ? "is" : "are"} high risk. ` : "None is high risk. "}
            {oldest && `The oldest was submitted ${formatRelative(oldest)}.`}
          </>
        )}
        {analysing.length > 0 &&
          ` ${plural(analysing.length, "more is", "more are")} being analysed and will join the queue.`}
      </p>

      {waiting.length > 0 && (
        <Section
          title="Waiting for you"
          aside={
            <Link to="/queue" className={link}>
              {waiting.length > shown.length ? `See all ${waiting.length}` : "Open the queue"}
            </Link>
          }
        >
          <ul aria-label="Documents waiting for your decision">
            {shown.map((row) => (
              <Row
                key={row.id}
                row={row}
                meta={
                  <>
                    {where(row)} · from {row.submitter_name ?? "an unknown sender"}
                    <Urgency row={row} />
                  </>
                }
                right={<RiskText risk={row.overall_risk} />}
                note={
                  <>
                    {openFindings(row.finding_counts) || "No open findings"} · {formatRelative(row.submitted_at)}
                  </>
                }
              />
            ))}
          </ul>
        </Section>
      )}

      {decided.length > 0 && (
        <Section
          title="Decided recently"
          aside={
            <Link to="/submissions?status=decided" className={link}>
              See all
            </Link>
          }
        >
          <ul aria-label="Recently decided documents">
            {decided.slice(0, 5).map((row) => (
              <Row
                key={row.id}
                row={row}
                meta={
                  <>
                    {where(row)} · from {row.submitter_name ?? "an unknown sender"}
                  </>
                }
                right={<StatusText status={row.status} />}
                note={formatRelative(row.reviewed_at)}
              />
            ))}
          </ul>
        </Section>
      )}
    </>
  );
}

function SubmitterDashboard({ rows }: { rows: SubmissionSummary[] }) {
  const attention = rows.filter((row) => row.status === "rejected" || row.status === "failed");
  const open = rows.filter((row) => ["analyzing", "pending", "in_review", "escalated"].includes(row.status));
  const approved = rows.filter((row) => row.status === "approved");

  if (rows.length === 0) {
    return (
      <>
        <h1 className="font-serif text-3xl font-semibold tracking-tight text-ink">Nothing submitted yet</h1>
        <p className="mt-2 max-w-2xl text-base text-ink-2">
          Submit marketing copy, a disclosure, a script or a policy to have it checked before it goes out. Results
          usually take one to two minutes, then a reviewer makes the decision.
        </p>
        <Button asChild variant="primary" size="lg" className="mt-6">
          <Link to="/submit">Submit a document</Link>
        </Button>
      </>
    );
  }

  const list = (items: SubmissionSummary[], label: string, note: (row: SubmissionSummary) => ReactNode) => (
    <ul aria-label={label}>
      {items.map((row) => (
        <Row key={row.id} row={row} meta={where(row)} right={<StatusText status={row.status} />} note={note(row)} />
      ))}
    </ul>
  );

  return (
    <>
      <h1 className="font-serif text-3xl font-semibold tracking-tight text-balance text-ink">
        {attention.length > 0
          ? `${plural(attention.length, "document needs", "documents need")} your attention`
          : open.length > 0
            ? `${plural(open.length, "document is", "documents are")} with the reviewers`
            : "All your documents have been decided"}
      </h1>
      <p className="mt-2 max-w-2xl text-base text-ink-2">
        {attention.length > 0 && open.length > 0 && `${plural(open.length, "more is", "more are")} with the reviewers. `}
        {approved.length > 0 ? `${plural(approved.length, "has", "have")} been approved.` : "Nothing has been approved yet."}
      </p>

      {attention.length > 0 && (
        <Section title="Needs your attention">
          {list(attention, "Documents that need your attention", (row) =>
            row.status === "failed" ? "The analysis did not finish. Submit it again." : "Open it to read the reviewer\u2019s notes.",
          )}
        </Section>
      )}
      {open.length > 0 && (
        <Section title="With the reviewers">
          {list(open, "Documents with the reviewers", (row) => `Submitted ${formatRelative(row.submitted_at)}`)}
        </Section>
      )}
      {approved.length > 0 && (
        <Section
          title="Approved"
          aside={
            approved.length > 5 && (
              <Link to="/submissions?status=approved" className={link}>
                See all {approved.length}
              </Link>
            )
          }
        >
          {list(approved.slice(0, 5), "Approved documents", (row) => `Approved ${formatRelative(row.reviewed_at)}`)}
        </Section>
      )}
    </>
  );
}

export default function DashboardPage() {
  const { isReviewer } = useAuth();
  const submissions = useSubmissions();
  const rows = submissions.data ?? NONE;

  return (
    <Page narrow>
      {submissions.isPending ? (
        <div aria-busy="true" aria-label="Loading">
          <Skeleton className="h-10 w-2/3" />
          <Skeleton className="mt-3 h-5 w-1/2" />
          <div className="mt-12 space-y-4">
            {Array.from({ length: 4 }, (_, index) => (
              <Skeleton key={index} className="h-12" />
            ))}
          </div>
        </div>
      ) : submissions.isError ? (
        <ErrorState what="your documents" error={submissions.error} onRetry={() => submissions.refetch()} />
      ) : isReviewer ? (
        <ReviewerDashboard rows={rows} />
      ) : (
        <SubmitterDashboard rows={rows} />
      )}
    </Page>
  );
}
