import { useState, type ReactNode } from "react";

import { SeverityText } from "@/components/status";
import { ConfirmDialog } from "@/components/ui/dialog";
import { toast } from "@/components/ui/toast";
import type { Conflict, Finding, RegulationCatalog, Severity } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { humanize } from "@/lib/format";

import { useMarkFalsePositive } from "./api";
import { NumberMark } from "./DocumentPane";
import { openFindings } from "./logic";

const action = "text-xs font-medium text-brand-700 underline decoration-brand-200 underline-offset-2 hover:decoration-brand-700";
const quiet = "text-ink-2 decoration-line-strong hover:decoration-ink";

async function copy(text: string, what: string) {
  try {
    await navigator.clipboard.writeText(text);
    toast.success("Copied", `${what} is on your clipboard.`);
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
    <div className="mt-2.5">
      <h4 className="text-xs font-semibold text-ink">{label}</h4>
      <div className="mt-0.5 text-sm text-ink-2">{children}</div>
    </div>
  );
}

function Quoted({ children }: { children: ReactNode }) {
  return <blockquote className="border-l-2 border-line-strong pl-2.5 font-serif text-base text-ink-2">{children}</blockquote>;
}

function Rule({ citation }: { citation: string }) {
  return (
    <p className="mt-1 text-xs text-ink-3">
      Rule <span className="font-mono text-ink-2">{citation}</span>
    </p>
  );
}

interface ItemProps {
  id: string;
  number: number;
  severity: Exclude<Severity, "pass">;
  title: string;
  /** The line under the title: the regulation, or the kind of contradiction. */
  under: ReactNode;
  selected: boolean;
  onSelect: () => void;
  children: ReactNode;
}

/** One numbered finding or contradiction. Only the chosen one is opened out; the rest stay one line each. */
function Item({ id, number, severity, title, under, selected, onSelect, children }: ItemProps) {
  return (
    <li id={`finding-${id}`} className={cn("scroll-mt-2 border-b border-line", selected && "bg-brand-50/60 shadow-[inset_3px_0_0_var(--color-brand-600)]")}>
      <h3>
        <button
          type="button"
          aria-expanded={selected}
          onClick={onSelect}
          className={cn("flex w-full items-start gap-2.5 px-3 py-2.5 text-left -outline-offset-2", !selected && "hover:bg-sunken")}
        >
          <NumberMark number={number} severity={severity} className="mt-px" />
          <span className="min-w-0 flex-1">
            <span className="block text-sm font-semibold text-ink">{title}</span>
            <span className="mt-0.5 block text-xs font-normal text-ink-3">{under}</span>
          </span>
        </button>
      </h3>
      {selected && <div className="pr-3 pb-3 pl-[2.375rem]">{children}</div>}
    </li>
  );
}

function SetAside({ what, title }: { what: string; title: string }) {
  return (
    <li className="border-b border-line px-3 py-2 pl-[2.375rem]">
      <p className="text-xs text-ink-3">{what}</p>
      <p className="text-sm text-ink-3 line-through">{title}</p>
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
  /** The number each open finding carries, here and in the document. */
  numbers: Record<string, number>;
  /** The finding that is opened out. */
  selected: string | null;
  onSelect: (id: string) => void;
  /** Take the reader to the wording in the document. */
  onShow: (id: string) => void;
}

export function FindingsList({ submissionId, findings, regulations, canReview, located, numbers, selected, onSelect, onShow }: FindingsProps) {
  const [confirming, setConfirming] = useState<Finding | null>(null);
  const flag = useMarkFalsePositive(submissionId);
  const regulation = (finding: Finding) => regulationLabel(regulations, finding.regulation);

  const issues = openFindings(findings);
  const setAside = findings.filter((finding) => finding.severity !== "pass" && finding.is_false_positive);

  return (
    <>
      {issues.length === 0 ? (
        <p className="border-b border-line px-3 py-4 text-sm text-ink-2">
          {findings.length === 0
            ? "The analysis raised nothing against the regulations checked. A reviewer should still read the document."
            : "Nothing is open against the regulations checked."}
        </p>
      ) : (
        <ul aria-label="Open findings">
          {issues.map((finding) => {
            const wording = finding.suggested_wording?.trim();
            return (
              <Item
                key={finding.id}
                id={finding.id}
                number={numbers[finding.id] ?? 0}
                severity={finding.severity as Exclude<Severity, "pass">}
                title={finding.issue}
                under={
                  <>
                    <SeverityText severity={finding.severity} /> · {regulation(finding)}
                  </>
                }
                selected={selected === finding.id}
                onSelect={() => onSelect(finding.id)}
              >
                {finding.excerpt && <Quoted>&ldquo;{finding.excerpt.replace(/^["\u201c]+|["\u201d]+$/g, "")}&rdquo;</Quoted>}
                {finding.detail ? (
                  <Part label="Why it matters">
                    {finding.detail}
                    {finding.regulatory_citation && <Rule citation={finding.regulatory_citation} />}
                  </Part>
                ) : (
                  finding.regulatory_citation && <Rule citation={finding.regulatory_citation} />
                )}
                {finding.recommendation && <Part label="How to fix it">{finding.recommendation}</Part>}
                {wording && (
                  <div className="mt-2.5 border border-line bg-surface">
                    <div className="flex items-center justify-between gap-3 border-b border-line bg-sunken px-2.5 py-1">
                      <h4 className="text-xs font-semibold text-ink">Suggested wording</h4>
                      <button type="button" className={action} onClick={() => void copy(wording, "The suggested wording")}>
                        Copy wording
                      </button>
                    </div>
                    <p className="px-2.5 py-2 font-serif text-base text-ink">{wording}</p>
                    <p className="border-t border-line px-2.5 py-1 text-2xs text-ink-3">A draft from the analysis. Check it, and fill in anything in [brackets], before it is used.</p>
                  </div>
                )}
                <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5">
                  {located.has(finding.id) && (
                    <button type="button" className={action} onClick={() => onShow(finding.id)}>
                      Show in the document
                    </button>
                  )}
                  {finding.recommendation && !wording && (
                    <button type="button" className={action} onClick={() => void copy(finding.recommendation, "The suggested fix")}>
                      Copy the fix
                    </button>
                  )}
                  {canReview && (
                    <button type="button" className={cn(action, quiet)} onClick={() => setConfirming(finding)}>
                      Not an issue
                    </button>
                  )}
                </p>
              </Item>
            );
          })}
        </ul>
      )}

      {setAside.length > 0 && (
        <ul aria-label="Findings set aside">
          {setAside.map((finding) => (
            <SetAside key={finding.id} what={`Set aside as not an issue · ${regulation(finding)}`} title={finding.issue} />
          ))}
        </ul>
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

/** The checks the document passed. Listed apart, so they are never mistaken for issues. */
export function PassedList({ findings, regulations }: { findings: Finding[]; regulations: RegulationCatalog | undefined }) {
  const passed = findings.filter((finding) => finding.severity === "pass");
  if (passed.length === 0) return <p className="px-3 py-4 text-sm text-ink-2">No check was recorded as passed.</p>;
  return (
    <ul aria-label="Checks passed">
      {passed.map((finding) => (
        <li key={finding.id} className="border-b border-line px-3 py-2.5">
          <p className="text-sm font-medium text-ink">{finding.issue}</p>
          <p className="mt-0.5 text-xs text-ink-3">
            <SeverityText severity="pass" /> · {regulationLabel(regulations, finding.regulation)}
          </p>
          {finding.detail && <p className="mt-1 text-sm text-ink-2">{finding.detail}</p>}
          {finding.regulatory_citation && <Rule citation={finding.regulatory_citation} />}
        </li>
      ))}
    </ul>
  );
}

export interface ConflictsProps {
  submissionId: string;
  conflicts: Conflict[];
  canReview: boolean;
  located: Set<string>;
  numbers: Record<string, number>;
  selected: string | null;
  onSelect: (id: string) => void;
  onShow: (id: string) => void;
}

/** Statements in this document that contradict what the company has said before. */
export function ConflictsList({ submissionId, conflicts, canReview, located, numbers, selected, onSelect, onShow }: ConflictsProps) {
  const [confirming, setConfirming] = useState<Conflict | null>(null);
  const flag = useMarkFalsePositive(submissionId);
  const open = conflicts.filter((conflict) => !conflict.is_false_positive);
  const setAside = conflicts.filter((conflict) => conflict.is_false_positive);

  return (
    <>
      {open.length === 0 ? (
        <p className="border-b border-line px-3 py-4 text-sm text-ink-2">Nothing contradicts earlier communications.</p>
      ) : (
        <ul aria-label="Contradictions with earlier communications">
          {open.map((conflict) => (
            <Item
              key={conflict.id}
              id={conflict.id}
              number={numbers[conflict.id] ?? 0}
              severity={conflict.severity}
              title={conflict.title}
              under={
                <>
                  <SeverityText severity={conflict.severity} />
                  {conflict.category && ` · ${humanize(conflict.category)}`}
                </>
              }
              selected={selected === conflict.id}
              onSelect={() => onSelect(conflict.id)}
            >
              <h4 className="text-xs font-semibold text-ink">This document says</h4>
              <div className="mt-1">
                <Quoted>{conflict.new_doc_says}</Quoted>
              </div>
              <h4 className="mt-2.5 text-xs font-semibold text-ink">Earlier, the company said</h4>
              <div className="mt-1">
                <Quoted>{conflict.prior_says}</Quoted>
              </div>
              {conflict.prior_source && <p className="mt-1 text-xs text-ink-3">Source: {conflict.prior_source}</p>}
              {conflict.explanation && <Part label="Why it matters">{conflict.explanation}</Part>}
              {conflict.recommendation && <Part label="How to fix it">{conflict.recommendation}</Part>}
              <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5">
                {located.has(conflict.id) && (
                  <button type="button" className={action} onClick={() => onShow(conflict.id)}>
                    Show in the document
                  </button>
                )}
                {conflict.recommendation && (
                  <button type="button" className={action} onClick={() => void copy(conflict.recommendation, "The suggested fix")}>
                    Copy the fix
                  </button>
                )}
                {canReview && (
                  <button type="button" className={cn(action, quiet)} onClick={() => setConfirming(conflict)}>
                    Not a conflict
                  </button>
                )}
              </p>
            </Item>
          ))}
        </ul>
      )}
      {setAside.length > 0 && (
        <ul aria-label="Contradictions set aside">
          {setAside.map((conflict) => (
            <SetAside key={conflict.id} what="Set aside as not a conflict" title={conflict.title} />
          ))}
        </ul>
      )}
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
