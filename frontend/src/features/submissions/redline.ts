/**
 * The "Changes" view of a document: which passages are struck through, and what is written
 * in after them. The replacement wording is a draft from the analysis, shown for a reviewer
 * to check; nothing here changes the document that was submitted.
 */
import type { Segment } from "./locate";

/** For each passage of the document: whether it is replaced, and the wording that follows it. */
export interface Change {
  struck: boolean;
  /** Replacement wording that goes in after this passage, with the finding it belongs to. */
  inserts: { id: string; wording: string }[];
}

/**
 * A finding's wording can be cut into several passages where findings overlap. All of them
 * are struck through; the replacement goes in once, after the last.
 */
export function planChanges(segments: Segment[], wording: Record<string, string | undefined>): Change[] {
  const last: Record<string, number> = {};
  segments.forEach((segment, index) => {
    for (const id of segment.ids) if (wording[id]) last[id] = index;
  });
  return segments.map((segment, index) => ({
    struck: segment.ids.some((id) => Boolean(wording[id])),
    inserts: segment.ids.filter((id) => last[id] === index).map((id) => ({ id, wording: wording[id]! })),
  }));
}

/** The document with every suggested replacement applied, for copying into a new draft. */
export function revisedText(text: string, segments: Segment[], wording: Record<string, string | undefined>): string {
  const plan = planChanges(segments, wording);
  let out = "";
  let at = 0;
  segments.forEach((segment, index) => {
    const change = plan[index]!;
    out += text.slice(at, segment.start);
    if (!change.struck) out += text.slice(segment.start, segment.end);
    out += change.inserts.map((insert) => insert.wording).join(" ");
    at = segment.end;
  });
  return out + text.slice(at);
}
