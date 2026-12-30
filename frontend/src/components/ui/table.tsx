import { type ComponentProps, useEffect, useRef, useState } from "react";

import { cn } from "@/lib/cn";

/**
 * A data table: a grey header row over short ruled rows, so a screen holds many of them. Columns can hide by the width of
 * the table itself (`hidden @3xl:table-cell`), so it adapts to the space it is given, not
 * to the window. Anything left over scrolls sideways inside its own frame.
 */
export function Table({ className, ...props }: ComponentProps<"table">) {
  const frame = useRef<HTMLDivElement>(null);
  const [scrolls, setScrolls] = useState(false);

  // A frame that scrolls sideways has to be reachable by keyboard, or a keyboard user cannot see the
  // columns off the edge. One that fits is left out of the tab order.
  useEffect(() => {
    const element = frame.current;
    if (!element || typeof ResizeObserver === "undefined") return;
    const measure = () => setScrolls(element.scrollWidth > element.clientWidth + 1);
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    if (element.firstElementChild) observer.observe(element.firstElementChild);
    measure();
    return () => observer.disconnect();
  }, []);

  return (
    <div
      ref={frame}
      className="@container relative overflow-x-auto"
      {...(scrolls ? { tabIndex: 0, role: "group", "aria-label": "Table, scrolls sideways" } : {})}
    >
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
      className={cn("h-8 border-y border-line bg-sunken px-3 text-xs font-semibold whitespace-nowrap text-ink-2", className)}
      {...props}
    />
  );
}

export function Tr({ className, ...props }: ComponentProps<"tr">) {
  return <tr className={cn("border-b border-line [tbody>&]:hover:bg-sunken/60", className)} {...props} />;
}

export function Td({ className, ...props }: ComponentProps<"td">) {
  return <td className={cn("px-3 py-2 align-baseline text-ink-2", className)} {...props} />;
}
