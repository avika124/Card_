import { cn } from "@/lib/cn";

/** The ComplyLine mark and name. */
export function Brand({ className, onDark = false }: { className?: string; onDark?: boolean }) {
  return (
    <span className={cn("inline-flex items-center gap-2", className)}>
      <svg viewBox="0 0 28 28" className="size-5 shrink-0" aria-hidden>
        <rect width="28" height="28" className="fill-brand-600" />
        <path d="M7.5 13.5l4 4L20.5 8.5" fill="none" className="stroke-white" strokeWidth="2.5" strokeLinecap="square" />
        <path d="M7.5 21.5h13" className="stroke-white" strokeOpacity=".6" strokeWidth="2" />
      </svg>
      <span className={cn("text-base font-semibold", onDark ? "text-nav-ink" : "text-ink")}>ComplyLine</span>
    </span>
  );
}
