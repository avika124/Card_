import type { Finding, FindingCounts, Priority, Severity, SubmissionSummary } from "@/lib/api/types";

const URGENCY: Record<Priority, number> = { urgent: 0, high: 1, normal: 2 };

/** Most urgent first; within the same urgency, the one that has waited longest. */
export function byUrgency(a: SubmissionSummary, b: SubmissionSummary): number {
  return (
    (URGENCY[a.priority] ?? 2) - (URGENCY[b.priority] ?? 2) || a.submitted_at.localeCompare(b.submitted_at)
  );
}

/** Open findings by severity, leaving out anything set aside as a false positive. */
export function countOpen(findings: Finding[]): FindingCounts {
  const counts: FindingCounts = { high: 0, medium: 0, low: 0, pass: 0 };
  for (const finding of findings) if (!finding.is_false_positive) counts[finding.severity] += 1;
  return counts;
}

const ORDER: Record<Severity, number> = { high: 0, medium: 1, low: 2, pass: 3 };

/** Open findings, most serious first: the order they are numbered in, beside the document and in it. */
export function openFindings(findings: Finding[]): Finding[] {
  return findings.filter((finding) => finding.severity !== "pass" && !finding.is_false_positive).sort((a, b) => ORDER[a.severity] - ORDER[b.severity]);
}

/** The most serious open severity; "pass" when nothing is open. */
export function riskOf(counts: FindingCounts): Severity {
  return counts.high ? "high" : counts.medium ? "medium" : counts.low ? "low" : "pass";
}

/** "2 high, 1 medium": the open findings of a document, in words. */
export function findingCountsText(counts: FindingCounts | undefined): string {
  if (!counts) return "";
  const levels = (["high", "medium", "low"] as const).filter((level) => counts[level] > 0);
  return levels.map((level) => `${counts[level]} ${level}`).join(", ");
}
