import { planChanges, revisedText } from "./redline";

const text = "Enjoy 0% intro APR on purchases. No annual fee ever. Terms apply.";
const at = (words: string) => ({ start: text.indexOf(words), end: text.indexOf(words) + words.length });

describe("revisedText", () => {
  it("puts the suggested wording in place of the quoted wording and leaves the rest alone", () => {
    const segments = [{ ...at("0% intro APR"), ids: ["a"] }, { ...at("No annual fee ever"), ids: ["b"] }];
    expect(revisedText(text, segments, { a: "0% intro APR for 12 months, then [standard purchase APR]" })).toBe(
      "Enjoy 0% intro APR for 12 months, then [standard purchase APR] on purchases. No annual fee ever. Terms apply.",
    );
  });

  it("changes nothing when no finding has wording to offer", () => {
    expect(revisedText(text, [{ ...at("Terms apply"), ids: ["c"] }], {})).toBe(text);
  });

  it("writes a replacement once when its wording is cut into pieces by another finding", () => {
    // "a" quotes "0% intro APR on purchases"; "b" quotes "on purchases" inside it.
    const whole = at("0% intro APR on purchases");
    const inner = at("on purchases");
    const segments = [
      { start: whole.start, end: inner.start, ids: ["a"] },
      { start: inner.start, end: inner.end, ids: ["a", "b"] },
    ];
    const plan = planChanges(segments, { a: "a 0% introductory rate" });
    expect(plan.map((change) => change.struck)).toEqual([true, true]);
    expect(plan.map((change) => change.inserts.length)).toEqual([0, 1]);
    expect(revisedText(text, segments, { a: "a 0% introductory rate" })).toBe("Enjoy a 0% introductory rate. No annual fee ever. Terms apply.");
  });
});
