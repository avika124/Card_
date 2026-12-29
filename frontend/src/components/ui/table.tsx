import type { ComponentProps } from "react";

import { cn } from "@/lib/cn";

/**
 * A data table. Columns can hide by the width of the table itself (`hidden @3xl:table-cell`),
 * so it adapts to the space it is given, not to the window. Anything left over scrolls
 * sideways inside its own frame.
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
      className={cn(
        "h-10 border-b border-line bg-neutral-50 px-4 text-xs font-medium whitespace-nowrap text-ink-3 first:pl-5 last:pr-5",
        className,
      )}
      {...props}
    />
  );
}

export function Tr({ className, ...props }: ComponentProps<"tr">) {
  return <tr className={cn("border-b border-line last:border-b-0", className)} {...props} />;
}

export function Td({ className, ...props }: ComponentProps<"td">) {
  return <td className={cn("px-4 py-3 align-middle text-ink-2 first:pl-5 last:pr-5", className)} {...props} />;
}
