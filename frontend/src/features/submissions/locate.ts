/**
 * Finds where quoted wording sits in a document, so it can be highlighted.
 *
 * The quotes come from the analysis and rarely match the document character for character:
 * line breaks, quote marks and capitals differ. Matching ignores those differences, and the
 * positions returned are positions in the original text.
 */

export interface Quote {
  /** The finding (or contradiction) the quote belongs to. */
  id: string;
  quote: string;
}

/** A stretch of the document quoted by one or more findings. Segments never overlap. */
export interface Segment {
  start: number;
  end: number;
  ids: string[];
}

const SAME: Record<string, string> = {
  "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
  "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"',
  "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-",
  "\u00a0": " ",
};

/** The text in a comparable form, and for each of its characters the position it came from. */
function comparable(text: string): { value: string; origin: number[] } {
  let value = "";
  const origin: number[] = [];
  let lastWasSpace = true; // drops leading whitespace
  for (let index = 0; index < text.length; index++) {
    let char = SAME[text[index]!] ?? text[index]!;
    // Quote marks are left out altogether: the analysis adds and drops them freely.
    if (char === '"' || char === "'") continue;
    if (/\s/.test(char)) {
      if (lastWasSpace) continue;
      char = " ";
      lastWasSpace = true;
    } else {
      lastWasSpace = false;
      const lower = char.toLowerCase();
      if (lower.length === 1) char = lower;
    }
    value += char;
    origin.push(index);
  }
  return { value, origin };
}

const MIN_LENGTH = 4;

/** The versions of a quote worth searching for, most exact first. */
function candidates(quote: string): string[] {
  const whole = comparable(quote)
    .value.trim()
    .replace(/^(\.{3}|\u2026)\s*|\s*(\.{3}|\u2026)$/g, "")
    .trim();
  const found = [whole, whole.replace(/[.,;:!?]+$/, "")];
  // "first part ... last part": the analysis left something out, so try the longest part.
  const parts = whole.split(/\s*(?:\.{3}|\u2026)\s*/).filter((part) => part.length >= 12);
  if (parts.length > 1) found.push(...parts.sort((a, b) => b.length - a.length));
  return [...new Set(found)].filter((candidate) => candidate.length >= MIN_LENGTH);
}

export function locateQuotes(text: string, quotes: Quote[]): { segments: Segment[]; located: Set<string> } {
  const { value, origin } = comparable(text);
  const ranges: { start: number; end: number; id: string }[] = [];

  for (const { id, quote } of quotes) {
    for (const candidate of candidates(quote)) {
      const at = value.indexOf(candidate);
      if (at === -1) continue;
      ranges.push({ id, start: origin[at]!, end: origin[at + candidate.length - 1]! + 1 });
      break;
    }
  }

  // Two findings can quote the same or overlapping wording. Cut the ranges at every
  // boundary so that each piece of text appears once, carrying every finding that quotes it.
  const cuts = [...new Set(ranges.flatMap((range) => [range.start, range.end]))].sort((a, b) => a - b);
  const segments: Segment[] = [];
  for (let index = 0; index < cuts.length - 1; index++) {
    const start = cuts[index]!;
    const end = cuts[index + 1]!;
    const ids = ranges.filter((range) => range.start <= start && range.end >= end).map((range) => range.id);
    if (ids.length > 0) segments.push({ start, end, ids });
  }
  return { segments, located: new Set(ranges.map((range) => range.id)) };
}
