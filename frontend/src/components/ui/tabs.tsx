import { Tabs as Radix } from "radix-ui";
import type { ComponentProps, ReactNode } from "react";

import { cn } from "@/lib/cn";

export const Tabs = Radix.Root;

export function TabsList({ className, ...props }: ComponentProps<typeof Radix.List>) {
  return <Radix.List className={cn("flex overflow-x-auto border-b border-line", className)} {...props} />;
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
        "group -mb-px inline-flex h-9 shrink-0 items-center gap-1.5 border-b-2 border-transparent px-3 text-sm whitespace-nowrap text-ink-2 transition-colors hover:text-ink data-[state=active]:border-brand-600 data-[state=active]:font-semibold data-[state=active]:text-ink",
        className,
      )}
      {...props}
    >
      {children}
      {count !== undefined && (
        <span className="tabular font-mono text-2xs font-normal text-ink-3 group-data-[state=active]:text-ink-2">
          {count}
        </span>
      )}
    </Radix.Trigger>
  );
}

export function TabPanel({ className, ...props }: ComponentProps<typeof Radix.Content>) {
  return <Radix.Content className={cn("pt-4 focus-visible:outline-none", className)} {...props} />;
}
