import { useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { RiskText, StatusText } from "@/components/status";
import { Button } from "@/components/ui/button";
import { Segmented } from "@/components/ui/controls";
import { Callout, EmptyState, ErrorState, PageLoading } from "@/components/ui/feedback";
import { Spinner } from "@/components/ui/spinner";
import { Tab, TabPanel, Tabs, TabsList } from "@/components/ui/tabs";
import { toast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api/client";
import type { Decision, Submission, SubmissionDetail } from "@/lib/api/types";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/cn";
import { CHANNEL_LABEL, DECISION_LABEL, formatDateTime, formatDuration, humanize, plural } from "@/lib/format";

import { submissionKeys, useDocTypes, useRegulations, useSubmission, useSubmissionProgress } from "./api";
import { DecisionBar } from "./DecisionBar";
import { DocumentPane, type Note } from "./DocumentPane";
import { ConflictsList, FindingsList, PassedList } from "./Findings";
import { locateQuotes } from "./locate";
import { countOpen, openFindings, riskOf } from "./logic";
import { revisedText } from "./redline";

const SHORTCUTS_KEY = "complyline.shortcuts";

/** Single-key shortcuts can be switched off, and stay off, for people whose keyboard or speech software would trip them. */
function useShortcuts(): [boolean, (on: boolean) => void] {
  const [on, setOn] = useState(() => {
    try {
      return window.localStorage.getItem(SHORTCUTS_KEY) !== "off";
    } catch {
      return true;
    }
  });
  const set = useCallback((next: boolean) => {
    setOn(next);
    try {
      window.localStorage.setItem(SHORTCUTS_KEY, next ? "on" : "off");
    } catch {
      // Private browsing: the choice lasts for this visit only.
    }
  }, []);
  return [on, set];
}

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
    <div className="max-w-xl" role="status">
      <h2 className="flex items-center gap-2.5 text-lg font-semibold text-ink">
        <Spinner className="size-4 text-ink-2" />
        Analysing the document
      </h2>
      <p className="mt-2 text-sm text-ink-2">
        Checking it against {submission.regulations.length} {submission.regulations.length === 1 ? "regulation" : "regulations"}
        {submission.run_conflict ? " and earlier company communications" : ""}. This usually takes one to two minutes.
      </p>
      <p className="tabular mt-3 font-mono text-sm text-ink-2">{formatDuration(elapsed)} so far</p>
      <p className="mt-3 text-sm text-ink-2">You can leave this page. The results will be here when you come back, and you will get a notification.</p>
      {elapsed > 300 && (
        <Callout tone="warning" className="mt-4" title="This is taking longer than usual">
          Long documents can take several minutes. If it does not finish, an administrator can check System status.
        </Callout>
      )}
    </div>
  );
}

function Failed({ submission }: { submission: Submission }) {
  return (
    <Callout
      tone="danger"
      title="The analysis could not be completed"
      className="max-w-3xl"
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

function inWords(parts: string[]): string {
  if (parts.length <= 1) return parts.join("");
  return `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}`;
}

/** Where the reader was last sent, and whether the keyboard goes there too. */
interface Focus {
  id: string;
  target: "document" | "finding";
  keyboard: boolean;
}

type Pane = "findings" | "conflicts" | "passed" | "history";

function Results({ data, onDecided }: { data: SubmissionDetail; onDecided?: (decision: Decision) => void }) {
  const { submission, findings, conflicts, reviews } = data;
  const { isReviewer } = useAuth();
  const regulations = useRegulations();
  const [shortcuts, setShortcuts] = useShortcuts();

  const counts = countOpen(findings);
  const issues = counts.high + counts.medium + counts.low;
  const open = useMemo(() => openFindings(findings), [findings]);
  const openConflicts = useMemo(() => conflicts.filter((conflict) => !conflict.is_false_positive), [conflicts]);
  const passed = findings.filter((finding) => finding.severity === "pass").length;
  const latest = reviews[0];
  const decided = submission.status === "approved" || submission.status === "rejected" || submission.status === "escalated";
  const showsConflicts = submission.run_conflict || conflicts.length > 0;
  const text = submission.document_text ?? "";

  // Number the open findings, then the contradictions, and find the wording behind each in the document.
  const { segments, located, notes, numbers, order, wording } = useMemo(() => {
    const noted: Record<string, Note> = {};
    const numbered: Record<string, number> = {};
    const drafts: Record<string, string | undefined> = {};
    open.forEach((finding, index) => {
      numbered[finding.id] = index + 1;
      drafts[finding.id] = finding.suggested_wording?.trim() || undefined;
      noted[finding.id] = { severity: finding.severity as Note["severity"], title: finding.issue, number: index + 1, kind: "finding", wording: drafts[finding.id] };
    });
    openConflicts.forEach((conflict, index) => {
      numbered[conflict.id] = open.length + index + 1;
      noted[conflict.id] = { severity: conflict.severity, title: conflict.title, number: open.length + index + 1, kind: "conflict" };
    });
    const quotes = [
      ...open.map((finding) => ({ id: finding.id, quote: finding.excerpt })),
      ...openConflicts.map((conflict) => ({ id: conflict.id, quote: conflict.new_doc_says })),
    ];
    return { ...locateQuotes(text, quotes), notes: noted, numbers: numbered, order: [...open.map((finding) => finding.id), ...openConflicts.map((conflict) => conflict.id)], wording: drafts };
  }, [open, openConflicts, text]);

  const redrafted = open.filter((finding) => located.has(finding.id) && wording[finding.id]).length;

  // On a narrow screen only one of the two panes is shown at a time.
  const [view, setView] = useState<"findings" | "document">("findings");
  const [mode, setMode] = useState<"document" | "changes">("document");
  const [pane, setPane] = useState<Pane>("findings");
  const [selected, setSelected] = useState<string | null>(order[0] ?? null);
  const [focus, setFocus] = useState<Focus | null>(null);
  const [asking, setAsking] = useState<Decision | null>(null);

  // If the chosen finding is set aside, move on to the first that is still open.
  useEffect(() => {
    if (selected && !order.includes(selected)) setSelected(order[0] ?? null);
  }, [order, selected]);

  useEffect(() => {
    if (!focus) return;
    const frame = requestAnimationFrame(() => {
      const element =
        focus.target === "document" ? document.querySelector<HTMLElement>(`[data-anchor~="${focus.id}"]`) : document.getElementById(`finding-${focus.id}`);
      if (!element) return;
      const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
      element.scrollIntoView({ block: focus.target === "document" ? "center" : "nearest", behavior: reduced ? "auto" : "smooth" });
      if (focus.keyboard) (focus.target === "document" ? element : element.querySelector<HTMLElement>("button"))?.focus({ preventScroll: true });
    });
    return () => cancelAnimationFrame(frame);
  }, [focus]);

  const choose = useCallback(
    (id: string) => {
      setSelected(id);
      setPane(openConflicts.some((conflict) => conflict.id === id) ? "conflicts" : "findings");
    },
    [openConflicts],
  );

  /** From the list: open the finding out, and bring its wording into view beside it. */
  const fromList = useCallback(
    (id: string) => {
      choose(id);
      setFocus({ id, target: "document", keyboard: false });
    },
    [choose],
  );
  /** From the document: open the finding out and go to it. */
  function fromDocument(id: string) {
    choose(id);
    setView("findings");
    setFocus({ id, target: "finding", keyboard: true });
  }
  /** "Show in the document": go to the wording. */
  function toDocument(id: string) {
    choose(id);
    setView("document");
    setFocus({ id, target: "document", keyboard: true });
  }

  const canDecide = isReviewer && !decided;
  useEffect(() => {
    if (!shortcuts) return;
    function onKey(event: KeyboardEvent) {
      if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) return;
      const target = event.target instanceof HTMLElement ? event.target : null;
      if (target && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName))) return;
      if (document.querySelector('[role="dialog"], [role="alertdialog"], [role="menu"]')) return;
      const key = event.key.toLowerCase();
      if (key === "j" || key === "k") {
        if (order.length === 0) return;
        const at = selected ? order.indexOf(selected) : -1;
        const next = order[Math.min(order.length - 1, Math.max(0, at + (key === "j" ? 1 : -1)))];
        if (!next) return;
        event.preventDefault();
        choose(next);
        setFocus({ id: next, target: "document", keyboard: false });
        // Keep the opened-out finding in view in its own pane as well.
        requestAnimationFrame(() => document.getElementById(`finding-${next}`)?.scrollIntoView({ block: "nearest" }));
      } else if (canDecide && (key === "a" || key === "r" || key === "e")) {
        event.preventDefault();
        setAsking(key === "a" ? "approved" : key === "r" ? "rejected" : "escalated");
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [shortcuts, order, selected, choose, canDecide]);

  async function copyRevised() {
    try {
      await navigator.clipboard.writeText(revisedText(text, segments, wording));
      toast.success("Copied", "The document with the suggested wording is on your clipboard.");
    } catch {
      toast.error("Could not copy", "Select the text and copy it by hand.");
    }
  }

  const levels = (["high", "medium", "low"] as const).filter((level) => counts[level] > 0).map((level) => `${counts[level]} ${level}`);

  return (
    <>
      <div className="flex shrink-0 items-center justify-between gap-3 border-b border-line px-3 py-1.5 lg:hidden">
        <span className="text-xs text-ink-3">Showing</span>
        <Segmented
          label="Show"
          value={view}
          onChange={setView}
          options={[
            { value: "findings", label: `Findings (${issues + openConflicts.length})` },
            { value: "document", label: "Document" },
          ]}
        />
      </div>
      <div className="flex min-h-0 flex-1">
        <div className={cn(view === "document" ? "flex" : "hidden", "min-w-0 flex-1 flex-col bg-sunken lg:flex")}>
          <div className="flex shrink-0 flex-wrap items-center gap-x-3 gap-y-1.5 border-b border-line bg-surface px-3 py-1.5">
            <h2 className="min-w-0 flex-1 basis-40 truncate text-xs font-semibold text-ink">
              {submission.document_name && submission.document_name !== "Pasted Text" ? submission.document_name : "The document, as submitted"}
            </h2>
            {mode === "changes" && redrafted > 0 && (
              <Button size="sm" variant="ghost" onClick={() => void copyRevised()}>
                Copy the revised text
              </Button>
            )}
            <Segmented
              label="Document view"
              value={mode}
              onChange={setMode}
              options={[
                { value: "document", label: "Document" },
                { value: "changes", label: "Changes" },
              ]}
            />
          </div>
          <p className="shrink-0 border-b border-line bg-surface px-3 py-1 text-xs text-ink-3">
            {located.size === 0
              ? "Nothing is highlighted."
              : mode === "document"
                ? `${plural(located.size, "passage")} marked. Select one to see why.`
                : redrafted > 0
                  ? `${redrafted} of ${plural(located.size, "marked passage")} struck through, with suggested wording written in after. The wording is a draft from the analysis: check it before it is used.`
                  : "The analysis offered no replacement wording for this document. The marked passages still need rewording: open a finding to see how."}
          </p>
          <div className="min-h-0 flex-1 overflow-y-auto p-3 lg:p-5" tabIndex={0} role="region" aria-label="The document">
            <DocumentPane text={text} segments={segments} notes={notes} selected={selected} onSelect={fromDocument} mode={mode} />
          </div>
        </div>

        <div className={cn(view === "findings" ? "flex" : "hidden", "min-h-0 w-full min-w-0 shrink-0 flex-col border-line bg-surface lg:flex lg:w-[24rem] lg:border-l 2xl:w-[27rem]")}>
          <p className="shrink-0 border-b border-line px-3 py-2 text-xs text-ink-2">
            <RiskText risk={riskOf(counts)} className="text-sm" />
            {" \u2014 "}
            {issues === 0 ? "nothing is open against the regulations checked." : `${inWords(levels)} ${issues === 1 ? "finding is" : "findings are"} open.`}{" "}
            {!submission.run_conflict
              ? "It was not compared with earlier communications."
              : openConflicts.length > 0
                ? `${plural(openConflicts.length, "statement contradicts", "statements contradict")} earlier communications.`
                : "Nothing contradicts earlier communications."}
          </p>
          {decided && latest && (
            <Callout tone={latest.decision === "approved" ? "success" : latest.decision === "rejected" ? "danger" : "warning"} className="shrink-0 border-b border-line">
              <p>
                <span className="font-semibold text-ink">{DECISION_LABEL[latest.decision]}</span> by {latest.reviewer_name ?? "a reviewer"} on {formatDateTime(latest.reviewed_at)}.
              </p>
              {latest.notes && <p className="mt-1 max-h-32 overflow-y-auto whitespace-pre-wrap text-ink" tabIndex={0} role="group" aria-label="Reviewer's notes">{latest.notes}</p>}
            </Callout>
          )}
          <Tabs value={pane} onValueChange={(value) => setPane(value as Pane)} className="flex min-h-0 flex-1 flex-col">
            <TabsList className="shrink-0" aria-label="About this document">
              <Tab value="findings" count={issues}>
                Findings
              </Tab>
              {showsConflicts && (
                <Tab value="conflicts" count={openConflicts.length}>
                  Contradictions
                </Tab>
              )}
              <Tab value="passed" count={passed}>
                Passed
              </Tab>
              <Tab value="history" count={reviews.length}>
                History
              </Tab>
            </TabsList>
            <TabPanel value="findings" className="min-h-0 flex-1 overflow-y-auto pt-0">
              <FindingsList
                submissionId={submission.id}
                findings={findings}
                regulations={regulations.data}
                canReview={isReviewer}
                located={located}
                numbers={numbers}
                selected={selected}
                onSelect={fromList}
                onShow={toDocument}
              />
            </TabPanel>
            {showsConflicts && (
              <TabPanel value="conflicts" className="min-h-0 flex-1 overflow-y-auto pt-0">
                <ConflictsList
                  submissionId={submission.id}
                  conflicts={conflicts}
                  canReview={isReviewer}
                  located={located}
                  numbers={numbers}
                  selected={selected}
                  onSelect={fromList}
                  onShow={toDocument}
                />
              </TabPanel>
            )}
            <TabPanel value="passed" className="min-h-0 flex-1 overflow-y-auto pt-0">
              <PassedList findings={findings} regulations={regulations.data} />
            </TabPanel>
            <TabPanel value="history" className="min-h-0 flex-1 overflow-y-auto pt-0">
              {reviews.length === 0 ? (
                <p className="px-3 py-4 text-sm text-ink-2">No decision has been recorded yet.</p>
              ) : (
                <ol aria-label="Decisions, newest first">
                  {reviews.map((review) => (
                    <li key={review.id} className="border-b border-line px-3 py-2.5">
                      <p className="text-sm text-ink-2">
                        <span className="font-semibold text-ink">{DECISION_LABEL[review.decision] ?? humanize(review.decision)}</span> by {review.reviewer_name ?? "a reviewer"}
                      </p>
                      <p className="font-mono text-2xs text-ink-3">{formatDateTime(review.reviewed_at)}</p>
                      {review.notes && <p className="mt-1 text-sm whitespace-pre-wrap text-ink-2">{review.notes}</p>}
                    </li>
                  ))}
                </ol>
              )}
            </TabPanel>
          </Tabs>
        </div>
      </div>

      <DecisionBar
        submissionId={submission.id}
        status={submission.status}
        canReview={isReviewer}
        counts={counts}
        open={open}
        openConflicts={openConflicts.length}
        latest={latest}
        asking={asking}
        onAsk={setAsking}
        shortcuts={shortcuts}
        onShortcuts={setShortcuts}
        onDecided={onDecided}
      />
    </>
  );
}

/** One line of facts under the title: its state, who sent it, when, and what it was checked against. */
function Facts({ submission }: { submission: Submission }) {
  const regulations = useRegulations();
  const docTypes = useDocTypes();
  const facts = [
    `${submission.submitter_name ?? "Unknown sender"}, ${formatDateTime(submission.submitted_at)}`,
    docTypes.data?.[submission.doc_type] ?? humanize(submission.doc_type),
    CHANNEL_LABEL[submission.channel] ?? humanize(submission.channel),
    submission.product === "general" ? "" : submission.product,
    `Checked against ${submission.regulations.map((id) => regulations.data?.[id]?.label ?? id.toUpperCase()).join(", ")}`,
  ].filter(Boolean);
  return (
    <p className="mt-0.5 text-xs text-ink-3">
      <StatusText status={submission.status} />
      {submission.priority === "urgent" && <span className="font-medium text-danger-700"> · Urgent</span>}
      {submission.priority === "high" && <span className="font-medium text-warning-700"> · High priority</span>}
      {" · "}
      {facts.join(" · ")}
    </p>
  );
}

interface Props {
  id: string;
  /** The link back to the list this document was opened from. */
  back: { to: string; label: string; className?: string };
  /** Called after a decision is recorded, so a queue can move on to the next document. */
  onDecided?: (decision: Decision) => void;
}

/** The review screen for one document: the document, what was found in it, and the decision, all in view at once. */
export function Workbench({ id, back, onDecided }: Props) {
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
        title="Submission not found"
        description="It may have been removed, or you may not have access to it."
        action={
          <Button asChild variant="primary">
            <Link to={back.to}>Back to {back.label.toLowerCase()}</Link>
          </Button>
        }
        className="p-6"
      />
    ) : (
      <ErrorState what="this submission" error={detail.error} onRetry={() => detail.refetch()} className="p-6" />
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
    <div className="flex h-full min-h-0 flex-col bg-surface">
      <header className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-2 border-b border-line px-3 py-2">
        <div className="min-w-0 flex-1 basis-72">
          <Link to={back.to} className={cn("mb-0.5 inline-flex items-center gap-1 text-xs font-medium text-ink-3 hover:text-ink", back.className)}>
            <ArrowLeft className="size-3.5" aria-hidden />
            {back.label}
          </Link>
          <h1 className="truncate text-base font-semibold text-ink">{submission.title}</h1>
          <Facts submission={submission} />
        </div>
        {assessed && (
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            {isReviewer && (
              <Button asChild size="sm">
                <Link to={`/pricing/check?submission=${submission.id}`}>Check pricing</Link>
              </Button>
            )}
            <Button size="sm" onClick={downloadReport} loading={downloading}>
              Download report
            </Button>
          </div>
        )}
      </header>
      {submission.status === "analyzing" ? (
        <div className="min-h-0 flex-1 overflow-y-auto p-6">
          <Analyzing submission={submission} />
        </div>
      ) : submission.status === "failed" ? (
        <div className="min-h-0 flex-1 overflow-y-auto p-6">
          <Failed submission={submission} />
        </div>
      ) : (
        <Results key={submission.id} data={detail.data} onDecided={onDecided} />
      )}
    </div>
  );
}
