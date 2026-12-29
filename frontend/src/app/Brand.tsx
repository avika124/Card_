import { cn } from "@/lib/cn";

/** The ComplyLine mark and name. */
export function Brand({ className, onDark = false }: { className?: string; onDark?: boolean }) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <svg viewBox="0 0 32 32" className="size-7 shrink-0" aria-hidden>
        <rect width="32" height="32" rx="8" className="fill-brand-600" />
        <path d="M9 15.5l4.5 4.5L23 9.5" fill="none" stroke="#fff" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
        <path d="M9 24.5h14" stroke="#fff" strokeOpacity=".6" strokeWidth="2.5" strokeLinecap="round" />
      </svg>
      <span className={cn("text-base font-semibold tracking-tight", onDark ? "text-white" : "text-ink")}>ComplyLine</span>
    </span>
  );
}
