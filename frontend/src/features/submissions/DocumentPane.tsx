import type { KeyboardEvent, ReactNode } from "react";

import type { Severity } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { plural } from "@/lib/format";

import type { Segment } from "./locate";

type Level = Exclude<Severity, "pass">;

const RANK: Record<Level, number> = { high: 0, medium: 1, low: 2 };
const MARK: Record<Level, string> = {
  high: "bg-danger-100 decoration-danger-500 hover:bg-danger-200",
  medium: "bg-warning-100 decoration-warning-500 hover:bg-warning-200",
  low: "bg-info-100 decoration-info-500 hover:bg-info-200",
};
const MARK_SELECTED: Record<Level, string> = {
  high: "bg-danger-200 decoration-danger-600",
  medium: "bg-warning-200 decoration-warning-700",
  low: "bg-info-200 decoration-info-700",
};

/** What a highlighted passage points to. */
export interface Note {
  severity: Level;
  title: string;
}

interface Props {
  /** The file name, when the document was uploaded. */
  name: string;
  text: string;
  /** The passages to highlight, in order, not overlapping. */
  segments: Segment[];
  notes: Record<string, Note>;
  selected: string | null;
  onSelect: (id: string) => void;
}

/** The document exactly as submitted, with the wording behind each open finding highlighted. */
export function DocumentPane({ name, text, segments, notes, selected, onSelect }: Props) {
  const pieces: ReactNode[] = [];
  let at = 0;
  for (const segment of segments) {
    const ids = segment.ids.filter((id) => notes[id]).sort((a, b) => RANK[notes[a]!.severity] - RANK[notes[b]!.severity]);
    const first = ids[0];
    if (!first) continue;
    if (segment.start > at) pieces.push(text.slice(at, segment.start));
    const words = text.slice(segment.start, segment.end);
    const isSelected = selected !== null && ids.includes(selected);
    const level = notes[isSelected ? selected : first]!.severity;
    const target = isSelected ? selected : first;
    pieces.push(
      <span
        key={segment.start}
        role="button"
        tabIndex={0}
        data-anchor={ids.join(" ")}
        aria-label={`${words.trim()}. Go to the finding: ${notes[target]!.title}`}
        aria-pressed={isSelected}
        onClick={() => onSelect(target)}
        onKeyDown={(event: KeyboardEvent) => {
          if (event.key !== "Enter" && event.key !== " ") return;
          event.preventDefault();
          onSelect(target);
        }}
        className={cn(
          "cursor-pointer rounded-sm box-decoration-clone px-0.5 underline decoration-2 underline-offset-[5px] transition-colors",
          isSelected ? cn(MARK_SELECTED[level], "outline-2 outline-ink/70") : MARK[level],
        )}
      >
        {words}
      </span>,
    );
    at = segment.end;
  }
  if (at < text.length) pieces.push(text.slice(at));

  const marked = pieces.filter((piece) => typeof piece !== "string").length;

  return (
    <section aria-label="The document" className="rounded-md border border-line bg-surface">
      <header className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b border-line px-6 py-3">
        <h2 className="text-13 font-medium text-ink">{name && name !== "Pasted Text" ? name : "The document, as submitted"}</h2>
        <p className="text-13 text-ink-3">
          {marked > 0 ? `${plural(marked, "passage")} highlighted. Select one to see why.` : "Nothing is highlighted."}
        </p>
      </header>
      {text.trim() ? (
        <div className="px-6 py-5 font-serif text-[1.0625rem] leading-[1.75] break-words whitespace-pre-wrap text-ink">{pieces}</div>
      ) : (
        <p className="px-6 py-8 text-sm text-ink-3">The text of this document is not available.</p>
      )}
    </section>
  );
}
