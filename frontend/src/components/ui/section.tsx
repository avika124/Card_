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
      <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-2 border-b border-ink pb-2">
        <h2 className="font-serif text-lg font-semibold text-ink">{title}</h2>
        {actions && <div className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-2 text-13">{actions}</div>}
      </div>
      {description && <p className="mt-2 max-w-3xl text-13 text-ink-3">{description}</p>}
    </header>
  );
}

export function SectionBody({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("pt-4", className)} {...props} />;
}

/** The filter-and-search row above a list. Its rule is the top of the list. */
export function Toolbar({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("flex flex-wrap items-center justify-between gap-x-4 gap-y-3 border-b border-ink pb-3", className)} {...props} />;
}

/** The text style for a link inside running text. */
export const textLink =
  "rounded-sm font-medium text-brand-700 underline decoration-brand-200 underline-offset-4 hover:decoration-brand-700";
