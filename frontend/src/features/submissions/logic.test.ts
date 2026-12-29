import type { Finding, SubmissionSummary } from "@/lib/api/types";

import { byUrgency, countOpen, riskOf } from "./logic";

const finding = (severity: Finding["severity"], is_false_positive = false): Finding => ({
  id: `${severity}-${Math.random()}`,
  regulation: "udaap",
  severity,
  issue: "",
  detail: "",
  regulatory_citation: "",
  excerpt: "",
  recommendation: "",
  is_false_positive,
});

const row = (id: string, priority: SubmissionSummary["priority"], submitted_at: string) =>
  ({ id, priority, submitted_at }) as SubmissionSummary;

describe("countOpen and riskOf", () => {
  it("leaves out findings set aside as false positives", () => {
    const counts = countOpen([finding("high", true), finding("medium"), finding("medium"), finding("pass")]);
    expect(counts).toEqual({ high: 0, medium: 2, low: 0, pass: 1 });
    expect(riskOf(counts)).toBe("medium");
  });
  it("is the most serious open severity, and a pass when nothing is open", () => {
    expect(riskOf(countOpen([finding("low"), finding("high")]))).toBe("high");
    expect(riskOf(countOpen([finding("pass")]))).toBe("pass");
    expect(riskOf(countOpen([]))).toBe("pass");
  });
});

describe("byUrgency", () => {
  it("puts urgent first, then high, and the longest-waiting first within a level", () => {
    const rows = [
      row("normal-new", "normal", "2026-06-03T00:00:00Z"),
      row("high", "high", "2026-06-04T00:00:00Z"),
      row("normal-old", "normal", "2026-06-01T00:00:00Z"),
      row("urgent", "urgent", "2026-06-05T00:00:00Z"),
    ];
    expect(rows.sort(byUrgency).map((item) => item.id)).toEqual(["urgent", "high", "normal-old", "normal-new"]);
  });
});
