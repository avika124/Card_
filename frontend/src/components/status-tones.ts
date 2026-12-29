/** The chart colour that stands for each state, matching the chips in status.tsx. */
import type { FigureTone } from "@/components/ui/figures";
import type { Severity } from "@/lib/api/types";

export const SEVERITY_FIGURE_TONE: Record<Severity, FigureTone> = {
  high: "danger",
  medium: "warning",
  low: "info",
  pass: "success",
};
