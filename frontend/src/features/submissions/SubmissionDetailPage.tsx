import { useQueryClient } from "@tanstack/react-query";
import { FileSearch } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";

import { RiskText, StatusText } from "@/components/status";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { FilterTabs } from "@/components/ui/controls";
import { Callout, EmptyState, ErrorState, PageLoading } from "@/components/ui/feedback";
import { Page, PageHeader } from "@/components/ui/layout";
import { Spinner } from "@/components/ui/spinner";
import { toast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api/client";
import type { Submission, SubmissionDetail } from "@/lib/api/types";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/cn";
import { CHANNEL_LABEL, DECISION_LABEL, formatDateTime, formatDuration, humanize, plural } from "@/lib/format";

import { submissionKeys, useDocTypes, useRegulations, useSubmission, useSubmissionProgress } from "./api";
import { DecisionPanel } from "./DecisionPanel";
import { DocumentPane, type Note } from "./DocumentPane";
import { ConflictsList, FindingsList } from "./Findings";
import { locateQuotes } from "./locate";
import { countOpen, riskOf } from "./logic";

const link = "font-medium text-brand-700 underline decoration-brand-200 underline-offset-4 hover:decoration-brand-700";

function Analyzing({ submission }: { submission: Submission }) {
  const queryClient = useQueryClient();
  const progress = useSubmissionProgress(submission.id, true);
  const [now, setNow] = useState(Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  // When the analysis ends, load the results (or the failure) in place.
  const done = progress.data?.done;
  useEffect(() => {
    if (!done) return;
    void queryClient.invalidateQueries({ queryKey: submissionKeys.all });
    void queryClient.invalidateQueries({ queryKey: submissionKeys.analytics });
  }, [done, queryClient]);

  const started = new Date(submission.submitted_at).getTime();
  const elapsed = Number.isFinite(started) ? Math.max(0, Math.round((now - started) / 1000)) : 0;

  return (
    <Card>
      <div className="flex flex-col items-center px-6 py-14 text-center" role="status">
        <Spinner className="size-8 text-ink-2" />
        <h2 className="mt-5 font-serif text-xl font-semibold text-ink">Analysing the document</h2>
        <p className="mt-1 max-w-md text-sm text-ink-3">
          Checking it against {submission.regulations.length}{" "}
          {submission.regulations.length === 1 ? "regulation" : "regulations"}
          {submission.run_conflict ? " and earlier company communications" : ""}. This usually takes one to two minutes.
        </p>
        <p className="tabular mt-4 text-sm font-medium text-ink-2">{formatDuration(elapsed)} so far</p>
        <p className="mt-4 text-13 text-ink-3">
          You can leave this page. The results will be here when you come back, and you will get a notification.
        </p>
        {elapsed > 300 && (
          <Callout tone="warning" className="mt-6 max-w-md text-left" title="This is taking longer than usual">
            Long documents can take several minutes. If it does not finish, an administrator can check System status.
          </Callout>
        )}
      </div>
    </Card>
  );
}

function Failed({ submission }: { submission: Submission }) {
  return (
    <Callout
      tone="danger"
      title="The analysis could not be completed"
      action={
        <Button asChild size="sm">
          <Link to="/submit">Submit again</Link>
        </Button>
      }
    >
      <p>{submission.analysis_error || "The analysis failed."}</p>
      <p className="mt-1">Nothing was assessed, so this document has no findings. Submit it again to retry.</p>
    </Callout>
  );
}

function SectionHeading({ id, title, note }: { id?: string; title: string; note?: ReactNode }) {
  return (
    <div id={id} className="mt-10 flex scroll-mt-20 items-baseline justify-between gap-4 border-b border-ink pb-2 first:mt-0">
      <h2 className="font-serif text-lg font-semibold text-ink">{title}</h2>
      {note && <p className="text-13 text-ink-3">{note}</p>}
    </div>
  );
}

function inWords(parts: string[]): string {
  if (parts.length <= 1) return parts.join("");
  return `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}`;
}

/** Where the reader was last sent: a passage in the document, or a finding in the list. */
interface Focus {
  id: string;
  target: "document" | "finding";
}

function Results({ data }: { data: SubmissionDetail }) {
  const { submission, findings, conflicts, reviews } = data;
  const { isReviewer } = useAuth();
  const regulations = useRegulations();
  const counts = countOpen(findings);
  const issues = counts.high + counts.medium + counts.low;
  const openConflicts = conflicts.filter((conflict) => !conflict.is_false_positive);
  const latest = reviews[0];
  const decided = submission.status === "approved" || submission.status === "rejected" || submission.status === "escalated";

  // Find the wording behind each open finding, so the document can show it.
  const { segments, located, notes } = useMemo(() => {
    const open = findings.filter((finding) => finding.severity !== "pass" && !finding.is_false_positive);
    const disputed = conflicts.filter((conflict) => !conflict.is_false_positive);
    const noted: Record<string, Note> = {};
    for (const finding of open) noted[finding.id] = { severity: finding.severity as Note["severity"], title: finding.issue };
    for (const conflict of disputed) noted[conflict.id] = { severity: conflict.severity, title: conflict.title };
    const quotes = [
      ...open.map((finding) => ({ id: finding.id, quote: finding.excerpt })),
      ...disputed.map((conflict) => ({ id: conflict.id, quote: conflict.new_doc_says })),
    ];
    return { ...locateQuotes(submission.document_text ?? "", quotes), notes: noted };
  }, [findings, conflicts, submission.document_text]);

  // On a narrow screen only one of the two is shown at a time.
  const [view, setView] = useState<"findings" | "document">("findings");
  const [focus, setFocus] = useState<Focus | null>(null);

  useEffect(() => {
    if (!focus) return;
    const frame = requestAnimationFrame(() => {
      const element =
        focus.target === "document"
          ? document.querySelector<HTMLElement>(`[data-anchor~="${focus.id}"]`)
          : document.getElementById(`finding-${focus.id}`);
      if (!element) return;
      const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
      element.scrollIntoView({ block: "center", behavior: reduced ? "auto" : "smooth" });
      (focus.target === "document" ? element : element.querySelector<HTMLElement>("h3"))?.focus({ preventScroll: true });
    });
    return () => cancelAnimationFrame(frame);
  }, [focus]);

  function show(id: string, target: Focus["target"]) {
    setView(target === "document" ? "document" : "findings");
    setFocus({ id, target });
  }

  const open = (["high", "medium", "low"] as const).filter((level) => counts[level] > 0).map((level) => `${counts[level]} ${level}`);
  const earlier = isReviewer && !decided ? reviews : reviews.slice(1);

  return (
    <>
      <FilterTabs
        label="Show"
        value={view}
        onChange={setView}
        className="mb-5 xl:hidden"
        options={[
          { value: "findings", label: "Findings", count: issues + openConflicts.length },
          { value: "document", label: "Document" },
        ]}
      />
      <div className="grid items-start gap-x-10 gap-y-8 xl:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        <div
          className={cn(
            view === "document" ? "block" : "hidden",
            "min-w-0 xl:sticky xl:top-[4.5rem] xl:block xl:max-h-[calc(100dvh-5.5rem)] xl:overflow-y-auto",
          )}
        >
          <DocumentPane
            name={submission.document_name}
            text={submission.document_text ?? ""}
            segments={segments}
            notes={notes}
            selected={focus?.id ?? null}
            onSelect={(id) => show(id, "finding")}
          />
        </div>

        <div className={cn(view === "findings" ? "block" : "hidden", "min-w-0 xl:block")}>
          <p className="text-base text-ink-2">
            <RiskText risk={riskOf(counts)} className="text-base" />
            {" \u2014 "}
            {issues === 0
              ? "nothing is open against the regulations checked."
              : `${inWords(open)} ${issues === 1 ? "finding is" : "findings are"} open.`}{" "}
            {!submission.run_conflict
              ? "It was not compared with earlier communications."
              : openConflicts.length > 0
                ? `${plural(openConflicts.length, "statement contradicts", "statements contradict")} earlier communications.`
                : "Nothing contradicts earlier communications."}
            {isReviewer && !decided && (
              <>
                {" "}
                <a href="#decision" className={link}>
                  Go to your decision
                </a>
              </>
            )}
          </p>

          <SectionHeading title="Findings" note={issues > 0 ? "Most serious first" : undefined} />
          <FindingsList
            submissionId={submission.id}
            findings={findings}
            regulations={regulations.data}
            canReview={isReviewer}
            located={located}
            selected={focus?.id ?? null}
            onShow={(id) => show(id, "document")}
          />

          {conflicts.length > 0 && (
            <>
              <SectionHeading title="Contradictions with earlier communications" />
              <ConflictsList
                submissionId={submission.id}
                conflicts={conflicts}
                canReview={isReviewer}
                located={located}
                selected={focus?.id ?? null}
                onShow={(id) => show(id, "document")}
              />
            </>
          )}

          <SectionHeading id="decision" title={isReviewer && !decided ? "Your decision" : "Decision"} />
          <div className="px-4 pt-4">
            {isReviewer ? (
              <DecisionPanel submissionId={submission.id} status={submission.status} openHigh={counts.high} latest={latest} />
            ) : latest ? (
              <>
                <p className="text-sm text-ink-2">
                  <span className="font-medium text-ink">{DECISION_LABEL[latest.decision]}</span> by {latest.reviewer_name ?? "a reviewer"} on{" "}
                  {formatDateTime(latest.reviewed_at)}.
                </p>
                {latest.notes && <p className="mt-2 border-l-2 border-line-strong pl-3 text-sm whitespace-pre-wrap text-ink">{latest.notes}</p>}
              </>
            ) : (
              <p className="text-sm text-ink-2">
                A reviewer in Compliance or Legal makes the decision. You will get a notification when they do.
              </p>
            )}
          </div>

          {earlier.length > 0 && (
            <>
              <SectionHeading title={isReviewer && !decided ? "History" : "Earlier decisions"} />
              <ol>
                {earlier.map((review) => (
                  <li key={review.id} className="border-b border-line px-4 py-3">
                    <p className="text-sm text-ink-2">
                      <span className="font-medium text-ink">{DECISION_LABEL[review.decision] ?? humanize(review.decision)}</span> by{" "}
                      {review.reviewer_name ?? "a reviewer"}
                      <span className="text-ink-3"> · {formatDateTime(review.reviewed_at)}</span>
                    </p>
                    {review.notes && <p className="mt-1 text-sm whitespace-pre-wrap text-ink-2">{review.notes}</p>}
                  </li>
                ))}
              </ol>
            </>
          )}
        </div>
      </div>
    </>
  );
}

/** One line of facts under the title: who sent it, when, and what it is. */
function Facts({ submission }: { submission: Submission }) {
  const regulations = useRegulations();
  const docTypes = useDocTypes();
  const facts = [
    `Submitted by ${submission.submitter_name ?? "an unknown sender"}, ${formatDateTime(submission.submitted_at)}`,
    docTypes.data?.[submission.doc_type] ?? humanize(submission.doc_type),
    CHANNEL_LABEL[submission.channel] ?? humanize(submission.channel),
    submission.product === "general" ? "" : submission.product,
  ].filter(Boolean);
  return (
    <>
      <p className="text-sm text-ink-2">
        <StatusText status={submission.status} />
        {submission.priority === "urgent" && <span className="font-medium text-danger-700"> · Urgent</span>}
        {submission.priority === "high" && <span className="font-medium text-warning-700"> · High priority</span>}
        {" · "}
        {facts.join(" · ")}
      </p>
      <p className="mt-1 text-13 text-ink-3">
        Checked against {submission.regulations.map((id) => regulations.data?.[id]?.label ?? id.toUpperCase()).join(", ")}.
      </p>
    </>
  );
}

export default function SubmissionDetailPage() {
  const { id = "" } = useParams();
  const { isReviewer } = useAuth();
  const detail = useSubmission(id);
  const [downloading, setDownloading] = useState(false);

  const title = detail.data?.submission.title;
  useEffect(() => {
    if (title) document.title = `${title} · ComplyLine`;
  }, [title]);

  if (detail.isPending) return <PageLoading />;
  if (detail.isError) {
    const missing = detail.error instanceof ApiError && (detail.error.status === 404 || detail.error.status === 403);
    return missing ? (
      <EmptyState
        icon={FileSearch}
        title="Submission not found"
        description="It may have been removed, or you may not have access to it."
        action={
          <Button asChild variant="primary">
            <Link to="/submissions">Back to submissions</Link>
          </Button>
        }
        className="py-24"
      />
    ) : (
      <ErrorState what="this submission" error={detail.error} onRetry={() => detail.refetch()} className="py-24" />
    );
  }

  const { submission } = detail.data;
  const assessed = submission.status !== "analyzing" && submission.status !== "failed";

  async function downloadReport() {
    setDownloading(true);
    try {
      const name = submission.title.replace(/[^\w-]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 60) || "submission";
      await api.download(`/submissions/${submission.id}/docx`, `${name}_compliance_report.docx`);
    } catch (cause) {
      toast.error("Could not download the report", cause instanceof Error ? cause.message : undefined);
    } finally {
      setDownloading(false);
    }
  }

  return (
    <Page>
      <PageHeader
        back={{ to: "/submissions", label: "Submissions" }}
        title={submission.title}
        actions={
          assessed && (
            <>
              {isReviewer && (
                <Button asChild>
                  <Link to={`/pricing/check?submission=${submission.id}`}>Check pricing</Link>
                </Button>
              )}
              <Button onClick={downloadReport} loading={downloading}>
                Download report
              </Button>
            </>
          )
        }
      >
        <Facts submission={submission} />
      </PageHeader>
      {submission.status === "analyzing" ? (
        <Analyzing submission={submission} />
      ) : submission.status === "failed" ? (
        <Failed submission={submission} />
      ) : (
        <Results data={detail.data} />
      )}
    </Page>
  );
}
