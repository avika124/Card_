/**
 * Figures: numbers and simple proportions.
 *
 * Rules these follow: colour never carries meaning alone (every part is named and
 * counted in text beside it); text uses text colours, never the data colour; bars
 * are thin with a 2px gap between touching parts.
 */
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { cn } from "@/lib/cn";
import { formatCompact, formatNumber } from "@/lib/format";

import { Tooltip } from "./menu";

export type FigureTone = "danger" | "warning" | "info" | "success" | "neutral" | "brand";

const FILL: Record<FigureTone, string> = {
  danger: "bg-danger-500",
  warning: "bg-warning-500",
  info: "bg-info-500",
  success: "bg-success-500",
  neutral: "bg-neutral-500",
  brand: "bg-brand-500",
};

interface StatTileProps {
  label: string;
  value: number | string;
  /** A line of context under the number. */
  note?: ReactNode;
  icon?: LucideIcon;
  /** Makes the whole tile a link to where the number comes from. */
  to?: string;
  className?: string;
}

export function StatTile({ label, value, note, icon: Icon, to, className }: StatTileProps) {
  const body = (
    <>
      <div className="flex items-center justify-between gap-2">
        <span className="text-13 font-medium text-ink-3">{label}</span>
        {Icon && <Icon className="size-4 text-ink-disabled" aria-hidden />}
      </div>
      <div className="mt-2 text-2xl font-semibold tracking-tight text-ink">
        {typeof value === "number" ? formatCompact(value) : value}
      </div>
      {note && <div className="mt-1 text-13 text-ink-3">{note}</div>}
    </>
  );
  const classes = cn("block rounded-lg border border-line bg-surface p-4 shadow-xs", className);
  return to ? (
    <Link to={to} className={cn(classes, "transition-colors hover:border-line-strong hover:bg-neutral-50")}>
      {body}
    </Link>
  ) : (
    <div className={classes}>{body}</div>
  );
}

export interface Part {
  key: string;
  label: string;
  value: number;
  tone: FigureTone;
}

interface SegmentedBarProps {
  /** What the whole bar shows, for screen readers: "Submissions by status". */
  label: string;
  parts: Part[];
  className?: string;
}

/** One whole split into named parts, with the name and count of each part listed beneath. */
export function SegmentedBar({ label, parts, className }: SegmentedBarProps) {
  const total = parts.reduce((sum, part) => sum + part.value, 0);
  const shown = parts.filter((part) => part.value > 0);
  const share = (value: number) => (total ? Math.round((value / total) * 100) : 0);
  const summary = shown.map((part) => `${part.label} ${part.value} (${share(part.value)}%)`).join(", ");
  return (
    <div className={className}>
      <div className="flex h-2 gap-0.5" role="img" aria-label={`${label}: ${summary || "no data"}`}>
        {shown.length === 0 && <div className="h-full flex-1 rounded-full bg-neutral-100" />}
        {shown.map((part) => (
          <Tooltip key={part.key} label={`${part.label}: ${formatNumber(part.value)} (${share(part.value)}%)`}>
            <div
              className={cn("h-full min-w-1.5 rounded-full", FILL[part.tone])}
              style={{ flexGrow: part.value, flexBasis: 0 }}
            />
          </Tooltip>
        ))}
      </div>
      <ul className="mt-4 space-y-2">
        {parts.map((part) => (
          <li key={part.key} className="flex items-center gap-2.5 text-sm">
            <span className={cn("size-2.5 shrink-0 rounded-full", FILL[part.tone])} aria-hidden />
            <span className="min-w-0 flex-1 truncate text-ink-2">{part.label}</span>
            <span className="tabular font-medium text-ink">{formatNumber(part.value)}</span>
            <span className="tabular w-10 text-right text-13 text-ink-3">{share(part.value)}%</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

interface BarListProps {
  rows: { key: string; label: ReactNode; value: number; tone?: FigureTone }[];
  /** Column heading for the numbers, for screen readers. */
  valueLabel: string;
  className?: string;
}

/** Ranked horizontal bars: each row is a name, a thin bar from a shared baseline, and its number. */
export function BarList({ rows, valueLabel, className }: BarListProps) {
  const max = Math.max(1, ...rows.map((row) => row.value));
  return (
    <ul className={cn("space-y-3", className)}>
      {rows.map((row) => (
        <li key={row.key} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1.5">
          <div className="min-w-0 text-sm text-ink-2">{row.label}</div>
          <div className="tabular text-sm font-medium text-ink">
            {formatNumber(row.value)}
            <span className="sr-only"> {valueLabel}</span>
          </div>
          <div className="col-span-2 h-2 rounded-r-sm bg-neutral-100" aria-hidden>
            <div
              className={cn("h-full rounded-r-sm", FILL[row.tone ?? "brand"])}
              style={{ width: `${Math.max(2, (row.value / max) * 100)}%` }}
            />
          </div>
        </li>
      ))}
    </ul>
  );
}
