import type { KeyboardEvent, ReactNode } from "react";

import type { Severity } from "@/lib/api/types";
import { cn } from "@/lib/cn";

import type { Segment } from "./locate";
import { planChanges } from "./redline";

type Level = Exclude<Severity, "pass">;

const MARK: Record<Level, string> = {
  high: "bg-danger-50 decoration-danger-600 hover:bg-danger-100",
  medium: "bg-warning-50 decoration-warning-500 hover:bg-warning-100",
  low: "bg-info-50 decoration-info-500 hover:bg-info-100",
};
const MARK_SELECTED: Record<Level, string> = {
  high: "bg-danger-100 decoration-danger-600",
  medium: "bg-warning-100 decoration-warning-700",
  low: "bg-info-100 decoration-info-700",
};
const NUMBER_TONE: Record<Level, string> = {
  high: "bg-danger-600 text-white",
  medium: "bg-warning-700 text-white",
  low: "bg-info-700 text-white",
};

/** What a marked passage points to. */
export interface Note {
  severity: Level;
  title: string;
  /** Its number in the list beside the document. */
  number: number;
  kind: "finding" | "conflict";
  /** Draft wording to put in place of the passage, when the analysis offered one. */
  wording?: string;
}

/** The small numbered square that ties a passage to its finding. */
export function NumberMark({ number, severity, className }: { number: number; severity: Level; className?: string }) {
  return (
    <span className={cn("tabular inline-flex size-4 shrink-0 items-center justify-center font-mono text-2xs leading-none font-semibold", NUMBER_TONE[severity], className)}>
      {number}
    </span>
  );
}

interface Props {
  text: string;
  /** The passages to mark, in order, not overlapping. */
  segments: Segment[];
  notes: Record<string, Note>;
  selected: string | null;
  onSelect: (id: string) => void;
  /** "document": as submitted, passages highlighted. "changes": struck through, with the suggested wording written in. */
  mode: "document" | "changes";
}

/** The document on its sheet, with the wording behind each open finding marked and numbered. */
export function DocumentPane({ text, segments, notes, selected, onSelect, mode }: Props) {
  const known = segments.map((segment) => ({ ...segment, ids: segment.ids.filter((id) => notes[id]).sort((a, b) => notes[a]!.number - notes[b]!.number) }));
  const wording = Object.fromEntries(Object.entries(notes).map(([id, note]) => [id, mode === "changes" ? note.wording : undefined]));
  const plan = planChanges(known, wording);
  const last: Record<string, number> = {};
  known.forEach((segment, index) => {
    for (const id of segment.ids) last[id] = index;
  });

  const pieces: ReactNode[] = [];
  let at = 0;
  known.forEach((segment, index) => {
    const first = segment.ids[0];
    if (!first) return;
    if (segment.start > at) pieces.push(text.slice(at, segment.start));
    const words = text.slice(segment.start, segment.end);
    const isSelected = selected !== null && segment.ids.includes(selected);
    const target = isSelected ? selected : first;
    const note = notes[target]!;
    const change = plan[index]!;
    pieces.push(
      <span
        key={segment.start}
        role="button"
        tabIndex={0}
        data-anchor={segment.ids.join(" ")}
        aria-label={`${words.trim()}. Go to ${note.kind === "conflict" ? "the contradiction" : "the finding"}: ${note.title}`}
        aria-pressed={isSelected}
        onClick={() => onSelect(target)}
        onKeyDown={(event: KeyboardEvent) => {
          if (event.key !== "Enter" && event.key !== " ") return;
          event.preventDefault();
          onSelect(target);
        }}
        className={cn(
          "cursor-pointer box-decoration-clone transition-colors",
          mode === "document" && cn("px-0.5 underline decoration-2 underline-offset-[5px]", isSelected ? MARK_SELECTED[note.severity] : MARK[note.severity]),
          mode === "changes" && !change.struck && cn("underline decoration-danger-600 underline-offset-[5px] hover:bg-danger-50", note.kind === "conflict" ? "decoration-wavy decoration-1" : "decoration-dashed decoration-2"),
          mode === "changes" && change.struck && "hover:bg-danger-50",
          isSelected && "outline-2 outline-offset-1 outline-brand-600",
        )}
      >
        {change.struck ? <del className="text-danger-700 decoration-danger-600 decoration-1">{words}</del> : words}
      </span>,
    );
    for (const id of segment.ids.filter((each) => last[each] === index)) {
      pieces.push(<NumberMark key={`n-${id}`} number={notes[id]!.number} severity={notes[id]!.severity} className="mx-1 align-[0.125em] font-sans" />);
    }
    for (const insert of change.inserts) {
      pieces.push(
        <ins key={`i-${insert.id}`} className="text-danger-700 underline decoration-danger-600 decoration-1 underline-offset-[5px]">
          {insert.wording}
        </ins>,
      );
    }
    at = segment.end;
  });
  if (at < text.length) pieces.push(text.slice(at));

  if (!text.trim()) return <p className="p-6 text-sm text-ink-3">The text of this document is not available.</p>;
  return (
    <div className="mx-auto max-w-[46rem] border border-line bg-surface px-6 py-6 font-serif text-[1rem] leading-[1.75] break-words whitespace-pre-wrap text-ink shadow-xs sm:px-10 sm:py-8">
      {pieces}
    </div>
  );
}
