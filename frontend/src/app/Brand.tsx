import { cn } from "@/lib/cn";

/** The ComplyLine mark and name. */
export function Brand({ className, onDark = false }: { className?: string; onDark?: boolean }) {
  return (
    <span className={cn("inline-flex items-center gap-2", className)}>
      <svg viewBox="0 0 28 28" className="size-6 shrink-0" aria-hidden>
        <rect width="28" height="28" rx="3" className={onDark ? "fill-white" : "fill-brand-700"} />
        <path
          d="M7.5 13.5l4 4L20.5 8.5"
          fill="none"
          className={onDark ? "stroke-brand-800" : "stroke-white"}
          strokeWidth="2.5"
          strokeLinecap="square"
        />
        <path d="M7.5 21.5h13" className={onDark ? "stroke-brand-800" : "stroke-white"} strokeOpacity=".55" strokeWidth="2" />
      </svg>
      <span className={cn("font-serif text-lg font-semibold tracking-tight", onDark ? "text-white" : "text-ink")}>ComplyLine</span>
    </span>
  );
}
