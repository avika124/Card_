import { cva, type VariantProps } from "class-variance-authority";
import { Slot } from "radix-ui";
import type { ComponentProps } from "react";

import { cn } from "@/lib/cn";

import { Spinner } from "./spinner";

const button = cva(
  "inline-flex shrink-0 items-center justify-center gap-2 rounded-md font-medium whitespace-nowrap transition-colors select-none disabled:pointer-events-none disabled:opacity-50 aria-disabled:pointer-events-none aria-disabled:opacity-50 [&_svg]:size-4 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        primary: "bg-brand-600 text-white shadow-xs hover:bg-brand-700 active:bg-brand-800",
        secondary:
          "border border-line-strong bg-surface text-ink shadow-xs hover:bg-neutral-50 active:bg-neutral-100",
        ghost: "text-ink-2 hover:bg-neutral-100 hover:text-ink active:bg-neutral-200",
        danger: "bg-danger-600 text-white shadow-xs hover:bg-danger-700",
        "danger-ghost": "text-danger-700 hover:bg-danger-50 active:bg-danger-100",
        link: "h-auto rounded-sm p-0 text-brand-600 underline-offset-4 hover:text-brand-700 hover:underline",
      },
      size: {
        sm: "h-8 px-3 text-13",
        md: "h-9 px-3.5 text-sm",
        lg: "h-11 px-5 text-sm",
        icon: "size-9",
        "icon-sm": "size-8",
      },
    },
    compoundVariants: [{ variant: "link", class: "h-auto px-0" }],
    defaultVariants: { variant: "secondary", size: "md" },
  },
);

export interface ButtonProps extends ComponentProps<"button">, VariantProps<typeof button> {
  /** Render the child (a link, usually) with button styling instead of a <button>. */
  asChild?: boolean;
  /** Show a spinner and block further clicks while work is in progress. */
  loading?: boolean;
}

export function Button({
  className,
  variant,
  size,
  asChild = false,
  loading = false,
  disabled,
  children,
  type,
  ...props
}: ButtonProps) {
  const classes = cn(button({ variant, size }), className);
  if (asChild) {
    return (
      <Slot.Root className={classes} {...props}>
        {children}
      </Slot.Root>
    );
  }
  return (
    <button type={type ?? "button"} className={classes} disabled={disabled || loading} aria-busy={loading || undefined} {...props}>
      {loading && <Spinner className="size-4" />}
      {children}
    </button>
  );
}
