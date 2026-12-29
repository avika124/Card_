import type { Analytics } from "@/lib/api/types";

export const LEVELS = [
  { key: "high", label: "High", fill: "bg-danger-500" },
  { key: "medium", label: "Medium", fill: "bg-warning-500" },
  { key: "low", label: "Low", fill: "bg-info-500" },
] as const;

export type Level = (typeof LEVELS)[number]["key"];

/** Findings per regulation, split by severity. Passed checks are left out: they are not issues. */
export function issuesByRegulation(rows: Analytics["top_regulations"]) {
  const byName = new Map<string, Record<Level, number>>();
  for (const row of rows) {
    if (row.severity === "pass") continue;
    const entry = byName.get(row.regulation) ?? { high: 0, medium: 0, low: 0 };
    entry[row.severity] += row.cnt;
    byName.set(row.regulation, entry);
  }
  return [...byName.entries()]
    .map(([regulation, counts]) => ({ regulation, counts, total: counts.high + counts.medium + counts.low }))
    .sort((a, b) => b.total - a.total || b.counts.high - a.counts.high);
}
