import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/feedback";
import { Field, Textarea } from "@/components/ui/field";
import { toast } from "@/components/ui/toast";
import type { Decision, Review, SubmissionStatus } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { DECISION_LABEL, formatDateTime } from "@/lib/format";

import { useRecordDecision } from "./api";

const OPTIONS: { value: Decision; label: string; hint: string }[] = [
  { value: "approved", label: "Approve", hint: "Cleared to go out as written." },
  { value: "rejected", label: "Reject", hint: "Must be changed and resubmitted." },
  { value: "escalated", label: "Escalate", hint: "Needs Legal or a senior reviewer." },
  { value: "in_review", label: "Mark as in review", hint: "You are working on it; no decision yet." },
];

const DONE: Record<Decision, string> = {
  approved: "Document approved",
  rejected: "Document rejected",
  escalated: "Document escalated",
  in_review: "Marked as in review",
};

interface Props {
  submissionId: string;
  status: SubmissionStatus;
  /** Open high-severity findings; approving over these asks for a note. */
  openHigh: number;
  latest: Review | undefined;
}

/** Where a reviewer records the decision on a document. */
export function DecisionPanel({ submissionId, status, openHigh, latest }: Props) {
  const [decision, setDecision] = useState<Decision | null>(null);
  const [notes, setNotes] = useState("");
  const [attempted, setAttempted] = useState(false);
  const record = useRecordDecision(submissionId);

  const decided = status === "approved" || status === "rejected" || status === "escalated";
  const [reopened, setReopened] = useState(false);

  if (decided && !reopened) {
    return (
      <div>
          <p className="text-sm text-ink-2">
            {latest ? (
              <>
                <span className="font-medium text-ink">{DECISION_LABEL[latest.decision]}</span> by{" "}
                {latest.reviewer_name ?? "a reviewer"} on {formatDateTime(latest.reviewed_at)}.
              </>
            ) : (
              "A decision has been recorded."
            )}
          </p>
          {latest?.notes && <p className="mt-2 rounded-md bg-neutral-50 p-3 text-sm whitespace-pre-wrap text-ink-2">{latest.notes}</p>}
          <Button className="mt-4" size="sm" onClick={() => setReopened(true)}>
            Change the decision
          </Button>
      </div>
    );
  }

  const needsNotes = decision === "rejected" || decision === "escalated";
  const notesProblem = needsNotes && !notes.trim() ? "Explain why, so the submitter knows what to change." : "";

  function save() {
    setAttempted(true);
    if (!decision || notesProblem) return;
    record.mutate(
      { decision, notes: notes.trim() },
      {
        onSuccess: () => {
          toast.success(DONE[decision], "The submitter has been notified.");
          setDecision(null);
          setNotes("");
          setAttempted(false);
          setReopened(false);
        },
      },
    );
  }

  return (
    <div className="space-y-4">
        <p className="text-13 text-ink-3">Recorded in the audit log with your name.</p>
        <fieldset>
          <legend className="sr-only">Decision</legend>
          <div className="grid gap-x-6 sm:grid-cols-2">
            {OPTIONS.map((option) => {
              const checked = decision === option.value;
              return (
                <label
                  key={option.value}
                  className={cn(
                    "flex cursor-pointer items-start gap-3 border-t border-line py-2.5 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-brand-500",
                    checked && "border-ink",
                  )}
                >
                  <input
                    type="radio"
                    name="decision"
                    value={option.value}
                    checked={checked}
                    onChange={() => setDecision(option.value)}
                    className="mt-1 size-4 shrink-0 accent-ink focus-visible:outline-none"
                  />
                  <span className="min-w-0">
                    <span className="block text-sm font-medium text-ink">{option.label}</span>
                    <span className="block text-13 text-ink-3">{option.hint}</span>
                  </span>
                </label>
              );
            })}
          </div>
          {attempted && !decision && (
            <p className="mt-2 text-13 text-danger-700" role="alert">
              Choose a decision.
            </p>
          )}
        </fieldset>

        {decision === "approved" && openHigh > 0 && (
          <Callout tone="warning" title={`${openHigh} high-severity ${openHigh === 1 ? "finding is" : "findings are"} still open`}>
            If you approve anyway, say why in the notes.
          </Callout>
        )}

        <Field
          label="Notes for the submitter"
          optional={!needsNotes}
          error={attempted ? notesProblem || undefined : undefined}
        >
          <Textarea
            rows={4}
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
            placeholder={needsNotes ? "What has to change, or what needs a second opinion." : "Anything the submitter should know."}
          />
        </Field>

        {record.isError && <Callout tone="danger">{record.error.message}</Callout>}

        <div className="flex flex-wrap gap-2">
          <Button variant="primary" onClick={save} loading={record.isPending}>
            Record decision
          </Button>
          {reopened && <Button onClick={() => setReopened(false)}>Cancel</Button>}
        </div>
    </div>
  );
}
