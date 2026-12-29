import type { ComponentProps, ReactNode } from "react";

import { cn } from "@/lib/cn";

/** One part of a page. Parts are separated by a ruled heading and space, not by boxes. */
export function Section({ className, ...props }: ComponentProps<"section">) {
  return <section className={cn("min-w-0", className)} {...props} />;
}

interface SectionHeaderProps {
  title: ReactNode;
  /** One line under the rule, for what the reader needs to know before the content. */
  description?: ReactNode;
  /** Links or buttons at the right of the heading. */
  actions?: ReactNode;
  /** Lets a link elsewhere on the page jump here. */
  id?: string;
  className?: string;
}

export function SectionHeader({ title, description, actions, id, className }: SectionHeaderProps) {
  return (
    <header id={id} className={cn("scroll-mt-20", className)}>
      <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-2 border-b border-line pb-2">
        <h2 className="text-base font-semibold text-ink">{title}</h2>
        {actions && <div className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-2 text-xs">{actions}</div>}
      </div>
      {description && <p className="mt-1.5 max-w-3xl text-xs text-ink-3">{description}</p>}
    </header>
  );
}

export function SectionBody({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("pt-3", className)} {...props} />;
}

/** The filter-and-search row above a list. */
export function Toolbar({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("flex flex-wrap items-center justify-between gap-x-4 gap-y-2 pb-2", className)} {...props} />;
}

/** The text style for a link inside running text. */
export const textLink =
  "font-medium text-brand-700 underline decoration-brand-200 underline-offset-2 hover:decoration-brand-700";
