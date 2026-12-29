import { useEffect, useId, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";

import type { HistoryPoint, TermUnit } from "@/lib/api/types";
import { formatDate } from "@/lib/format";

import { formatTerm } from "./format";

const HEIGHT = 240;
const MARGIN = { top: 16, right: 76, bottom: 30, left: 12 };

/** Round steps for the value axis, so its labels are numbers a person would pick. */
function ticks(low: number, high: number): number[] {
  if (low === high) return [low];
  const rough = (high - low) / 3;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].map((factor) => factor * power).find((candidate) => candidate >= rough) ?? rough;
  const out: number[] = [];
  for (let value = Math.floor(low / step) * step; value <= high + step * 0.999; value += step) out.push(Number(value.toFixed(6)));
  return out;
}

function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(720);
  useEffect(() => {
    const element = ref.current;
    if (!element || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => entry && setWidth(Math.max(280, Math.round(entry.contentRect.width))));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return [ref, width] as const;
}

interface HistoryChartProps {
  /** What is plotted, for the chart's name: "Late payment fee, up to". */
  label: string;
  unit: TermUnit;
  points: HistoryPoint[];
}

/**
 * The daily median of one term as a line. One series, one axis. Pointing at the chart, or
 * focusing it and using the arrow keys, reads out that day; the same figures are in the
 * table beneath it.
 */
export function HistoryChart({ label, unit, points }: HistoryChartProps) {
  const [ref, width] = useWidth();
  const [active, setActive] = useState<number | null>(null);
  const titleId = useId();

  const times = points.map((point) => new Date(`${point.date}T00:00:00Z`).getTime());
  const first = times[0] ?? 0;
  const last = times[times.length - 1] ?? 1;
  const values = points.map((point) => point.median);
  const scale = ticks(Math.min(...values), Math.max(...values));
  const bottom = scale[0] ?? 0;
  const top = scale[scale.length - 1] ?? 1;
  const innerWidth = width - MARGIN.left - MARGIN.right;
  const innerHeight = HEIGHT - MARGIN.top - MARGIN.bottom;
  const x = (time: number) => MARGIN.left + (last === first ? innerWidth / 2 : ((time - first) / (last - first)) * innerWidth);
  const y = (value: number) => MARGIN.top + (top === bottom ? innerHeight / 2 : (1 - (value - bottom) / (top - bottom)) * innerHeight);
  const path = points.map((point, index) => `${index ? "L" : "M"}${x(times[index]!).toFixed(1)},${y(point.median).toFixed(1)}`).join(" ");
  const shown = active === null ? null : points[active];
  const end = points[points.length - 1]!;

  function nearest(event: PointerEvent<SVGRectElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const at = event.clientX - box.left + MARGIN.left;
    let best = 0;
    times.forEach((time, index) => {
      if (Math.abs(x(time) - at) < Math.abs(x(times[best]!) - at)) best = index;
    });
    setActive(best);
  }

  function onKeyDown(event: KeyboardEvent<SVGSVGElement>) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    const from = active ?? points.length - 1;
    setActive(Math.min(points.length - 1, Math.max(0, from + (event.key === "ArrowLeft" ? -1 : 1))));
  }

  return (
    <div ref={ref} className="relative">
      <svg
        width={width}
        height={HEIGHT}
        role="img"
        aria-labelledby={titleId}
        tabIndex={0}
        onKeyDown={onKeyDown}
        onBlur={() => setActive(null)}
        className="block rounded-sm"
      >
        <title id={titleId}>
          {`${label}: daily median from ${formatDate(points[0]!.date)} to ${formatDate(end.date)}. Latest ${formatTerm(unit, end.median)}. Use the left and right arrow keys to read each day.`}
        </title>
        {scale.map((value) => (
          <g key={value}>
            <line x1={MARGIN.left} x2={width - MARGIN.right} y1={y(value)} y2={y(value)} className="stroke-line" strokeWidth={1} />
            <text x={width - MARGIN.right + 8} y={y(value)} dominantBaseline="middle" className="tabular fill-ink-3 text-[12px]">
              {formatTerm(unit, value)}
            </text>
          </g>
        ))}
        <text x={MARGIN.left} y={HEIGHT - 8} className="fill-ink-3 text-[12px]">
          {formatDate(points[0]!.date)}
        </text>
        <text x={width - MARGIN.right} y={HEIGHT - 8} textAnchor="end" className="fill-ink-3 text-[12px]">
          {formatDate(end.date)}
        </text>
        <path d={path} fill="none" className="stroke-chart-1" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
        {shown && active !== null && (
          <g aria-hidden>
            <line x1={x(times[active]!)} x2={x(times[active]!)} y1={MARGIN.top} y2={HEIGHT - MARGIN.bottom} className="stroke-ink-3" strokeWidth={1} />
            <circle cx={x(times[active]!)} cy={y(shown.median)} r={5} className="fill-chart-1 stroke-surface" strokeWidth={2} />
          </g>
        )}
        <rect
          x={MARGIN.left}
          y={0}
          width={innerWidth}
          height={HEIGHT - MARGIN.bottom}
          fill="transparent"
          onPointerMove={nearest}
          onPointerDown={nearest}
          onPointerLeave={() => setActive(null)}
        />
      </svg>
      {shown && active !== null && (
        <div
          role="status"
          className="pointer-events-none absolute top-2 z-10 w-44 rounded-sm border border-line-strong bg-surface px-3 py-2 text-13 shadow-md"
          style={x(times[active]!) > width / 2 ? { right: width - x(times[active]!) + 12 } : { left: x(times[active]!) + 12 }}
        >
          <p className="font-medium text-ink">{formatDate(shown.date)}</p>
          <dl className="tabular mt-1 grid grid-cols-[auto_1fr] gap-x-3 text-ink-2">
            <dt>Median</dt>
            <dd className="text-right font-medium text-ink">{formatTerm(unit, shown.median)}</dd>
            <dt>Average</dt>
            <dd className="text-right">{formatTerm(unit, shown.mean)}</dd>
            <dt>Range</dt>
            <dd className="text-right">
              {formatTerm(unit, shown.low)} – {formatTerm(unit, shown.high)}
            </dd>
            <dt>Cards</dt>
            <dd className="text-right">{shown.cards}</dd>
          </dl>
        </div>
      )}
    </div>
  );
}
