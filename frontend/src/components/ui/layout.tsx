import { ArrowLeft } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { cn } from "@/lib/cn";
import { initials } from "@/lib/format";

interface PageHeaderProps {
  title: ReactNode;
  description?: ReactNode;
  /** A "back to the list" link above the title. */
  back?: { to: string; label: string };
  /** Buttons at the right. */
  actions?: ReactNode;
  /** Chips or meta shown under the title. */
  children?: ReactNode;
}

export function PageHeader({ title, description, back, actions, children }: PageHeaderProps) {
  return (
    <header className="mb-4">
      {back && (
        <Link
          to={back.to}
          className="mb-2 inline-flex items-center gap-1.5 rounded-sm text-xs font-medium text-ink-3 hover:text-ink"
        >
          <ArrowLeft className="size-3.5" aria-hidden />
          {back.label}
        </Link>
      )}
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="min-w-0 flex-1 basis-80">
          <h1 className="text-xl font-semibold text-balance text-ink">{title}</h1>
          {description && <p className="mt-0.5 max-w-3xl text-sm text-ink-3">{description}</p>}
        </div>
        {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {children && <div className="mt-3">{children}</div>}
    </header>
  );
}

/** The standard page width and padding. */
export function Page({ children, narrow = false }: { children: ReactNode; narrow?: boolean }) {
  return (
    <div className={cn("mx-auto w-full px-4 py-5 lg:px-6", narrow ? "max-w-4xl" : "max-w-[90rem]")}>
      {children}
    </div>
  );
}

export function Avatar({ name, className }: { name: string; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex size-7 shrink-0 items-center justify-center bg-neutral-200 text-2xs font-semibold text-ink",
        className,
      )}
      aria-hidden
    >
      {initials(name)}
    </span>
  );
}

/** Term-and-value pairs, e.g. the facts about a submission. */
export function Facts({ items, className }: { items: { label: string; value: ReactNode }[]; className?: string }) {
  return (
    <dl className={cn("grid grid-cols-[auto_1fr] content-start gap-x-4 gap-y-1.5 text-sm", className)}>
      {items.map((item) => (
        <div key={item.label} className="contents">
          <dt className="text-ink-3">{item.label}</dt>
          <dd className="min-w-0 break-words text-ink">{item.value}</dd>
        </div>
      ))}
    </dl>
  );
}
