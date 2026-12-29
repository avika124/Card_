import { locateQuotes } from "./locate";

const text = "Enjoy 0% intro APR\nfor 15 months on purchases.\n\n\u201cNo fees, ever.\u201d Just rewards. Perfect for young professionals.";
const piece = (segment: { start: number; end: number }) => text.slice(segment.start, segment.end);

describe("locateQuotes", () => {
  it("finds a quote despite line breaks, capitals and curly quotes", () => {
    const { segments, located } = locateQuotes(text, [
      { id: "a", quote: '"0% Intro APR for 15 months"' },
      { id: "b", quote: '"No fees, ever."' },
    ]);
    expect(segments.map(piece)).toEqual(["0% intro APR\nfor 15 months", "No fees, ever."]);
    expect(segments.map((segment) => segment.ids)).toEqual([["a"], ["b"]]);
    expect(located).toEqual(new Set(["a", "b"]));
  });

  it("reports a quote that is not in the document as not located", () => {
    const { segments, located } = locateQuotes(text, [{ id: "a", quote: "annual fee of $95" }]);
    expect(segments).toEqual([]);
    expect(located.has("a")).toBe(false);
  });

  it("gives shared wording to every finding that quotes it, without overlapping segments", () => {
    const { segments } = locateQuotes(text, [
      { id: "a", quote: "No fees, ever. Just rewards." },
      { id: "b", quote: "Just rewards. Perfect for young professionals." },
    ]);
    expect(segments.map((segment) => [piece(segment).trim(), segment.ids])).toEqual([
      ["No fees, ever.\u201d", ["a"]],
      ["Just rewards.", ["a", "b"]],
      ["Perfect for young professionals.", ["b"]],
    ]);
    for (let index = 1; index < segments.length; index++) expect(segments[index]!.start).toBeGreaterThanOrEqual(segments[index - 1]!.end);
  });

  it("matches the longest part when the analysis shortened the quote with an ellipsis", () => {
    const { segments } = locateQuotes(text, [{ id: "a", quote: "0% intro APR ... Perfect for young professionals" }]);
    expect(segments.map(piece)).toEqual(["Perfect for young professionals"]);
  });

  it("ignores quotes too short to be meaningful", () => {
    expect(locateQuotes(text, [{ id: "a", quote: "0%" }, { id: "b", quote: "" }]).segments).toEqual([]);
  });
});
