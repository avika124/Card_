import { Tabs as Radix } from "radix-ui";
import type { ComponentProps, ReactNode } from "react";

import { cn } from "@/lib/cn";

export const Tabs = Radix.Root;

export function TabsList({ className, ...props }: ComponentProps<typeof Radix.List>) {
  return <Radix.List className={cn("flex gap-1 overflow-x-auto border-b border-line", className)} {...props} />;
}

interface TabProps extends ComponentProps<typeof Radix.Trigger> {
  /** A number shown beside the label (how many findings, and so on). */
  count?: number;
  children: ReactNode;
}

export function Tab({ className, count, children, ...props }: TabProps) {
  return (
    <Radix.Trigger
      className={cn(
        "group -mb-px inline-flex h-10 shrink-0 items-center gap-2 border-b-2 border-transparent px-3 text-sm font-medium text-ink-3 transition-colors hover:text-ink data-[state=active]:border-brand-600 data-[state=active]:text-brand-700",
        className,
      )}
      {...props}
    >
      {children}
      {count !== undefined && (
        <span className="tabular rounded-full bg-neutral-100 px-1.5 text-xs text-ink-2 group-data-[state=active]:bg-brand-50 group-data-[state=active]:text-brand-700">
          {count}
        </span>
      )}
    </Radix.Trigger>
  );
}

export function TabPanel({ className, ...props }: ComponentProps<typeof Radix.Content>) {
  return <Radix.Content className={cn("pt-5 focus-visible:outline-none", className)} {...props} />;
}
