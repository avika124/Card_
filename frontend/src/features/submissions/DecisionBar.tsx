import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Kbd } from "@/components/ui/controls";
import { Dialog } from "@/components/ui/dialog";
import { Callout } from "@/components/ui/feedback";
import { Field, Textarea } from "@/components/ui/field";
import { toast } from "@/components/ui/toast";
import type { Decision, Finding, FindingCounts, Review, SubmissionStatus } from "@/lib/api/types";
import { DECISION_LABEL, formatDateTime, plural } from "@/lib/format";

import { useRecordDecision } from "./api";

const ASK: Record<Decision, { title: string; hint: string }> = {
  approved: { title: "Approve this document", hint: "Cleared to go out as written." },
  rejected: { title: "Reject this document", hint: "It must be changed and submitted again." },
  escalated: { title: "Escalate this document", hint: "It needs Legal or a senior reviewer." },
  in_review: { title: "Mark as in review", hint: "You are working on it; no decision yet." },
};

const DONE: Record<Decision, string> = {
  approved: "Document approved",
  rejected: "Document rejected",
  escalated: "Document escalated",
  in_review: "Marked as in review",
};

/** The open findings as a numbered list, for the note that goes back to the submitter. */
function asNotes(findings: Finding[]): string {
  return findings
    .map((finding, index) => {
      const rule = finding.regulatory_citation ? ` (${finding.regulatory_citation})` : "";
      const fix = finding.recommendation ? ` ${finding.recommendation}` : "";
      return `${index + 1}. ${finding.issue}${rule}.${fix}`;
    })
    .join("\n");
}

interface Props {
  submissionId: string;
  status: SubmissionStatus;
  canReview: boolean;
  /** Open findings by severity; approving over high ones is called out. */
  counts: FindingCounts;
  /** The open findings in the order they are numbered, to put into the note. */
  open: Finding[];
  openConflicts: number;
  latest: Review | undefined;
  /** The decision being confirmed, if any. Held by the screen so that a key can ask for one. */
  asking: Decision | null;
  onAsk: (decision: Decision | null) => void;
  /** Whether the single-key shortcuts are on, and the switch for them. */
  shortcuts: boolean;
  onShortcuts: (on: boolean) => void;
  onDecided?: (decision: Decision) => void;
}

/** The strip along the foot of the review screen: what is open, and the decision. Every decision is confirmed in a dialog. */
export function DecisionBar({ submissionId, status, canReview, counts, open, openConflicts, latest, asking, onAsk, shortcuts, onShortcuts, onDecided }: Props) {
  const [notes, setNotes] = useState("");
  const [attempted, setAttempted] = useState(false);
  const [reopened, setReopened] = useState(false);
  const record = useRecordDecision(submissionId);

  // Each time the dialog opens it starts clean, apart from a note already typed.
  useEffect(() => {
    if (asking) {
      setAttempted(false);
      record.reset();
    }
  }, [asking]); // eslint-disable-line react-hooks/exhaustive-deps

  const decided = status === "approved" || status === "rejected" || status === "escalated";
  const deciding = canReview && (!decided || reopened);
  const issues = counts.high + counts.medium + counts.low;
  const tally = [
    ...(["high", "medium", "low"] as const).filter((level) => counts[level] > 0).map((level) => `${counts[level]} ${level}`),
    ...(openConflicts > 0 ? [plural(openConflicts, "contradiction")] : []),
  ];

  const needsNotes = asking === "rejected" || asking === "escalated";
  const notesProblem = needsNotes && !notes.trim() ? "Explain why, so the submitter knows what to change." : "";

  function save() {
    setAttempted(true);
    if (!asking || notesProblem) return;
    const decision = asking;
    record.mutate(
      { decision, notes: notes.trim() },
      {
        onSuccess: () => {
          toast.success(DONE[decision], "The submitter has been notified.");
          setNotes("");
          setReopened(false);
          onAsk(null);
          onDecided?.(decision);
        },
      },
    );
  }

  const keys = (key: string) => (shortcuts ? <Kbd>{key}</Kbd> : null);
  // The blue button is the one the findings point to; the reviewer still chooses.
  const leaning: Decision = issues + openConflicts > 0 ? "rejected" : "approved";

  return (
    <footer aria-label="Decision" className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-2 border-t border-line-strong bg-surface px-3 py-2">
      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-1 text-xs text-ink-2">
        {deciding ? (
          <span className="font-medium text-ink">{tally.length > 0 ? `${tally.join(" · ")} open` : "Nothing open"}</span>
        ) : decided ? (
          <span className="min-w-0 truncate">
            {latest ? (
              <>
                <span className="font-semibold text-ink">{DECISION_LABEL[latest.decision]}</span> by {latest.reviewer_name ?? "a reviewer"} on {formatDateTime(latest.reviewed_at)}
              </>
            ) : (
              "A decision has been recorded."
            )}
          </span>
        ) : (
          <span>A reviewer in Compliance or Legal makes the decision. You will get a notification when they do.</span>
        )}
        <button
          type="button"
          aria-pressed={shortcuts}
          onClick={() => onShortcuts(!shortcuts)}
          className="hidden items-center gap-1.5 whitespace-nowrap text-ink-3 underline decoration-line-strong underline-offset-2 hover:text-ink lg:inline-flex"
        >
          Keyboard shortcuts {shortcuts ? "on" : "off"}
        </button>
        {shortcuts && (
          <span className="hidden items-center gap-1 whitespace-nowrap text-ink-3 lg:inline-flex" aria-hidden>
            <Kbd>J</Kbd>
            <Kbd>K</Kbd> next and previous
          </span>
        )}
      </div>

      {deciding ? (
        <div className="flex flex-wrap items-center gap-2">
          {reopened && (
            <Button variant="ghost" onClick={() => setReopened(false)}>
              Cancel
            </Button>
          )}
          {status !== "in_review" && (
            <Button variant="ghost" onClick={() => onAsk("in_review")}>
              Mark as in review
            </Button>
          )}
          <Button onClick={() => onAsk("escalated")} aria-keyshortcuts={shortcuts ? "e" : undefined}>
            Escalate {keys("E")}
          </Button>
          <Button variant={leaning === "rejected" ? "primary" : "secondary"} onClick={() => onAsk("rejected")} aria-keyshortcuts={shortcuts ? "r" : undefined}>
            Reject {keys("R")}
          </Button>
          <Button variant={leaning === "approved" ? "primary" : "secondary"} onClick={() => onAsk("approved")} aria-keyshortcuts={shortcuts ? "a" : undefined}>
            Approve {keys("A")}
          </Button>
        </div>
      ) : (
        canReview && <Button onClick={() => setReopened(true)}>Change the decision</Button>
      )}

      {asking && (
        <Dialog
          open
          onOpenChange={(open) => !open && onAsk(null)}
          title={ASK[asking].title}
          description={`${ASK[asking].hint} Recorded in the audit log with your name.`}
          footer={
            <>
              <Button onClick={() => onAsk(null)}>Cancel</Button>
              <Button variant="primary" onClick={save} loading={record.isPending}>
                Record decision
              </Button>
            </>
          }
        >
          <div className="space-y-3">
            {asking === "approved" && counts.high > 0 && (
              <Callout tone="warning" title={`${counts.high} high-severity ${counts.high === 1 ? "finding is" : "findings are"} still open`}>
                If you approve anyway, say why in the notes.
              </Callout>
            )}
            <Field label="Notes for the submitter" optional={!needsNotes} error={attempted ? notesProblem || undefined : undefined}>
              <Textarea
                autoFocus
                rows={6}
                value={notes}
                onChange={(event) => setNotes(event.target.value)}
                placeholder={needsNotes ? "What has to change, or what needs a second opinion." : "Anything the submitter should know."}
              />
            </Field>
            {asking === "rejected" && open.length > 0 && (
              <Button size="sm" onClick={() => setNotes((current) => [current.trim(), asNotes(open)].filter(Boolean).join("\n\n"))}>
                Add the {plural(open.length, "open finding")} to the notes
              </Button>
            )}
            {record.isError && <Callout tone="danger">{record.error.message}</Callout>}
          </div>
        </Dialog>
      )}
    </footer>
  );
}
