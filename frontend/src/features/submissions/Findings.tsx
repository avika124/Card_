import { useState, type ReactNode } from "react";

import { SeverityText } from "@/components/status";
import { ConfirmDialog } from "@/components/ui/dialog";
import { toast } from "@/components/ui/toast";
import type { Conflict, Finding, RegulationCatalog, Severity } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { humanize, plural } from "@/lib/format";

import { useMarkFalsePositive } from "./api";

const ORDER: Record<Severity, number> = { high: 0, medium: 1, low: 2, pass: 3 };

const action =
  "rounded-sm text-13 font-medium text-brand-700 underline decoration-brand-200 underline-offset-4 hover:decoration-brand-700";

async function copy(text: string) {
  try {
    await navigator.clipboard.writeText(text);
    toast.success("Copied", "The suggested fix is on your clipboard.");
  } catch {
    toast.error("Could not copy", "Select the text and copy it by hand.");
  }
}

/** The analysis names a regulation by its id ("udaap") or by its label; show the catalog's wording either way. */
function regulationLabel(catalog: RegulationCatalog | undefined, value: string): string {
  const byId = catalog?.[value] ?? catalog?.[value.toLowerCase()];
  if (byId) return byId.label;
  const byLabel = Object.values(catalog ?? {}).find((entry) => entry.label.toLowerCase() === value.toLowerCase());
  if (byLabel) return byLabel.label;
  return /^[a-z0-9_-]{1,8}$/.test(value) ? value.toUpperCase() : value;
}

/** One of the labelled parts of a finding: why it matters, how to fix it. */
function Part({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="mt-3">
      <h4 className="text-13 font-semibold text-ink">{label}</h4>
      <div className="mt-0.5 text-sm leading-relaxed text-ink-2">{children}</div>
    </div>
  );
}

function Quoted({ children }: { children: ReactNode }) {
  return <blockquote className="mt-2 border-l-2 border-line-strong pl-3 font-serif text-base text-ink-2">{children}</blockquote>;
}

/** The frame of one finding or contradiction; `selected` marks the one whose wording is shown in the document. */
function Item({ id, selected, setAside, children }: { id: string; selected: boolean; setAside: boolean; children: ReactNode }) {
  return (
    <li
      id={id}
      className={cn(
        "scroll-mt-24 border-b border-line px-4 py-5 transition-colors",
        selected && "bg-surface shadow-[inset_3px_0_0_var(--color-ink)]",
        setAside && "py-3",
      )}
    >
      {children}
    </li>
  );
}

export interface FindingsProps {
  submissionId: string;
  findings: Finding[];
  regulations: RegulationCatalog | undefined;
  /** Reviewers can set a finding aside as a false positive. */
  canReview: boolean;
  /** The findings whose wording was found in the document. */
  located: Set<string>;
  /** The finding currently shown in the document. */
  selected: string | null;
  onShow: (id: string) => void;
}

export function FindingsList({ submissionId, findings, regulations, canReview, located, selected, onShow }: FindingsProps) {
  const [confirming, setConfirming] = useState<Finding | null>(null);
  const flag = useMarkFalsePositive(submissionId);
  const regulation = (finding: Finding) => regulationLabel(regulations, finding.regulation);

  const issues = findings.filter((finding) => finding.severity !== "pass" && !finding.is_false_positive).sort((a, b) => ORDER[a.severity] - ORDER[b.severity]);
  const setAside = findings.filter((finding) => finding.severity !== "pass" && finding.is_false_positive);
  const passed = findings.filter((finding) => finding.severity === "pass");

  return (
    <>
      {issues.length === 0 ? (
        <p className="border-b border-line px-4 py-5 text-sm text-ink-2">
          {findings.length === 0
            ? "The analysis raised nothing against the regulations checked. A reviewer should still read the document."
            : "Nothing is open against the regulations checked."}
        </p>
      ) : (
        <ul aria-label="Open findings">
          {issues.map((finding) => (
            <Item key={finding.id} id={`finding-${finding.id}`} selected={selected === finding.id} setAside={false}>
              <p className="text-13 text-ink-3">
                <SeverityText severity={finding.severity} /> · {regulation(finding)}
              </p>
              <h3 tabIndex={-1} className="mt-1 text-base font-semibold text-ink focus-visible:outline-none">
                {finding.issue}
              </h3>
              {finding.excerpt && <Quoted>&ldquo;{finding.excerpt.replace(/^["\u201c]+|["\u201d]+$/g, "")}&rdquo;</Quoted>}
              {finding.detail && (
                <Part label="Why it matters">
                  {finding.detail}
                  {finding.regulatory_citation && <span className="mt-1 block text-13 text-ink-3">Rule: {finding.regulatory_citation}</span>}
                </Part>
              )}
              {!finding.detail && finding.regulatory_citation && <p className="mt-2 text-13 text-ink-3">Rule: {finding.regulatory_citation}</p>}
              {finding.recommendation && <Part label="How to fix it">{finding.recommendation}</Part>}
              <p className="mt-4 flex flex-wrap gap-x-5 gap-y-2">
                {located.has(finding.id) && (
                  <button type="button" className={action} onClick={() => onShow(finding.id)}>
                    Show in the document
                  </button>
                )}
                {finding.recommendation && (
                  <button type="button" className={action} onClick={() => void copy(finding.recommendation)}>
                    Copy the fix
                  </button>
                )}
                {canReview && (
                  <button type="button" className={cn(action, "text-ink-2 decoration-line-strong hover:decoration-ink")} onClick={() => setConfirming(finding)}>
                    Not an issue
                  </button>
                )}
              </p>
            </Item>
          ))}
        </ul>
      )}

      {setAside.length > 0 && (
        <ul aria-label="Findings set aside">
          {setAside.map((finding) => (
            <Item key={finding.id} id={`finding-${finding.id}`} selected={false} setAside>
              <p className="text-13 text-ink-3">Set aside as not an issue · {regulation(finding)}</p>
              <h3 className="mt-0.5 text-sm text-ink-3 line-through">{finding.issue}</h3>
            </Item>
          ))}
        </ul>
      )}

      {passed.length > 0 && (
        <details className="group border-b border-line px-4 py-3">
          <summary className="rounded-sm text-sm font-medium text-ink-2 hover:text-ink">
            {plural(passed.length, "check")} passed
            <span className="font-normal text-ink-3"> · show</span>
          </summary>
          <ul className="mt-2 space-y-3 pb-2">
            {passed.map((finding) => (
              <li key={finding.id} className="text-sm">
                <p className="text-13 text-ink-3">
                  <SeverityText severity="pass" /> · {regulation(finding)}
                </p>
                <p className="mt-0.5 font-medium text-ink">{finding.issue}</p>
                {finding.detail && <p className="mt-0.5 text-ink-2">{finding.detail}</p>}
                {finding.regulatory_citation && <p className="mt-0.5 text-13 text-ink-3">Rule: {finding.regulatory_citation}</p>}
              </li>
            ))}
          </ul>
        </details>
      )}

      <ConfirmDialog
        open={confirming !== null}
        onOpenChange={(open) => !open && setConfirming(null)}
        title="Set this finding aside?"
        description={
          <>
            <span className="font-medium text-ink">{confirming?.issue}</span> will be marked as a false positive and no
            longer count towards the document&apos;s risk. This is recorded in the audit log and cannot be undone here.
          </>
        }
        confirmLabel="Set aside"
        loading={flag.isPending}
        onConfirm={() => {
          if (!confirming) return;
          flag.mutate(
            { kind: "findings", itemId: confirming.id },
            {
              onSuccess: () => {
                toast.success("Finding set aside");
                setConfirming(null);
              },
              onError: (error) => toast.error("Could not update the finding", error.message),
            },
          );
        }}
      />
    </>
  );
}

export interface ConflictsProps {
  submissionId: string;
  conflicts: Conflict[];
  canReview: boolean;
  located: Set<string>;
  selected: string | null;
  onShow: (id: string) => void;
}

/** Statements in this document that contradict what the company has said before. */
export function ConflictsList({ submissionId, conflicts, canReview, located, selected, onShow }: ConflictsProps) {
  const [confirming, setConfirming] = useState<Conflict | null>(null);
  const flag = useMarkFalsePositive(submissionId);

  return (
    <>
      <ul aria-label="Contradictions with earlier communications">
        {conflicts.map((conflict) =>
          conflict.is_false_positive ? (
            <Item key={conflict.id} id={`finding-${conflict.id}`} selected={false} setAside>
              <p className="text-13 text-ink-3">Set aside as not a conflict</p>
              <h3 className="mt-0.5 text-sm text-ink-3 line-through">{conflict.title}</h3>
            </Item>
          ) : (
            <Item key={conflict.id} id={`finding-${conflict.id}`} selected={selected === conflict.id} setAside={false}>
              <p className="text-13 text-ink-3">
                <SeverityText severity={conflict.severity} />
                {conflict.category && ` · ${humanize(conflict.category)}`}
              </p>
              <h3 tabIndex={-1} className="mt-1 text-base font-semibold text-ink focus-visible:outline-none">
                {conflict.title}
              </h3>
              <div className="mt-1 grid gap-x-6 sm:grid-cols-2">
                <div>
                  <h4 className="mt-3 text-13 font-semibold text-ink">This document says</h4>
                  <Quoted>{conflict.new_doc_says}</Quoted>
                </div>
                <div>
                  <h4 className="mt-3 text-13 font-semibold text-ink">Earlier, the company said</h4>
                  <Quoted>{conflict.prior_says}</Quoted>
                  {conflict.prior_source && <p className="mt-1 pl-3 text-13 text-ink-3">Source: {conflict.prior_source}</p>}
                </div>
              </div>
              {conflict.explanation && <Part label="Why it matters">{conflict.explanation}</Part>}
              {conflict.recommendation && <Part label="How to fix it">{conflict.recommendation}</Part>}
              <p className="mt-4 flex flex-wrap gap-x-5 gap-y-2">
                {located.has(conflict.id) && (
                  <button type="button" className={action} onClick={() => onShow(conflict.id)}>
                    Show in the document
                  </button>
                )}
                {conflict.recommendation && (
                  <button type="button" className={action} onClick={() => void copy(conflict.recommendation)}>
                    Copy the fix
                  </button>
                )}
                {canReview && (
                  <button type="button" className={cn(action, "text-ink-2 decoration-line-strong hover:decoration-ink")} onClick={() => setConfirming(conflict)}>
                    Not a conflict
                  </button>
                )}
              </p>
            </Item>
          ),
        )}
      </ul>
      <ConfirmDialog
        open={confirming !== null}
        onOpenChange={(open) => !open && setConfirming(null)}
        title="Set this conflict aside?"
        description={
          <>
            <span className="font-medium text-ink">{confirming?.title}</span> will be marked as a false positive. This is
            recorded in the audit log and cannot be undone here.
          </>
        }
        confirmLabel="Set aside"
        loading={flag.isPending}
        onConfirm={() => {
          if (!confirming) return;
          flag.mutate(
            { kind: "conflicts", itemId: confirming.id },
            {
              onSuccess: () => {
                toast.success("Conflict set aside");
                setConfirming(null);
              },
              onError: (error) => toast.error("Could not update the conflict", error.message),
            },
          );
        }}
      />
    </>
  );
}
