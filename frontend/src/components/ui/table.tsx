import type { ComponentProps } from "react";

import { cn } from "@/lib/cn";

/**
 * A data table, set like a ledger: ruled rows, no box. Columns can hide by the width of
 * the table itself (`hidden @3xl:table-cell`), so it adapts to the space it is given, not
 * to the window. Anything left over scrolls sideways inside its own frame.
 */
export function Table({ className, ...props }: ComponentProps<"table">) {
  return (
    <div className="@container relative overflow-x-auto">
      <table className={cn("w-full border-collapse text-left text-sm", className)} {...props} />
    </div>
  );
}

export function THead(props: ComponentProps<"thead">) {
  return <thead {...props} />;
}

export function Th({ className, ...props }: ComponentProps<"th">) {
  return (
    <th
      scope="col"
      className={cn("h-9 border-b border-line px-3 text-13 font-normal whitespace-nowrap text-ink-3 first:pl-1 last:pr-1", className)}
      {...props}
    />
  );
}

export function Tr({ className, ...props }: ComponentProps<"tr">) {
  return <tr className={cn("border-b border-line", className)} {...props} />;
}

export function Td({ className, ...props }: ComponentProps<"td">) {
  return <td className={cn("px-3 py-3 align-baseline text-ink-2 first:pl-1 last:pr-1", className)} {...props} />;
}
