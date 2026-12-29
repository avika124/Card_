import type { ComponentProps, ReactNode } from "react";

import { cn } from "@/lib/cn";

import { Button } from "./button";
import { Spinner } from "./spinner";

type CalloutTone = "info" | "success" | "warning" | "danger";

const CALLOUT: Record<CalloutTone, string> = {
  info: "border-info-500 bg-info-50",
  success: "border-success-500 bg-success-50",
  warning: "border-warning-500 bg-warning-50",
  danger: "border-danger-500 bg-danger-50",
};

interface CalloutProps {
  tone?: CalloutTone;
  title?: ReactNode;
  children?: ReactNode;
  /** A button or link shown at the right. */
  action?: ReactNode;
  className?: string;
}

/** An inline message that stays on the page: a warning, an error, a note. The words carry it; the colour only marks it. */
export function Callout({ tone = "info", title, children, action, className }: CalloutProps) {
  return (
    <div
      className={cn("flex items-start gap-3 rounded-sm border-l-[3px] px-4 py-3", CALLOUT[tone], className)}
      role={tone === "danger" ? "alert" : undefined}
    >
      <div className="min-w-0 flex-1 text-sm text-ink-2">
        {title && <p className="font-semibold text-ink">{title}</p>}
        {children && <div className={cn(title && "mt-0.5")}>{children}</div>}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}

interface EmptyStateProps {
  title: string;
  description?: ReactNode;
  /** What to do about it: usually one primary button. */
  action?: ReactNode;
  className?: string;
}

/** Shown where a list or result would be when there is nothing yet. Says why, and what to do. */
export function EmptyState({ title, description, action, className }: EmptyStateProps) {
  return (
    <div className={cn("px-1 py-8", className)}>
      <h3 className="text-base font-semibold text-ink">{title}</h3>
      {description && <p className="mt-1 max-w-xl text-sm text-ink-2">{description}</p>}
      {action && <div className="mt-4 flex flex-wrap gap-2">{action}</div>}
    </div>
  );
}

interface ErrorStateProps {
  /** What could not be loaded, e.g. "the review queue". */
  what?: string;
  error: unknown;
  onRetry?: () => void;
  className?: string;
}

/** Shown in place of content that failed to load, with the reason and a way to try again. */
export function ErrorState({ what = "this page", error, onRetry, className }: ErrorStateProps) {
  const reason = error instanceof Error ? error.message : "Something went wrong.";
  return (
    <div className={cn("px-1 py-8", className)} role="alert">
      <h3 className="text-base font-semibold text-danger-700">Could not load {what}</h3>
      <p className="mt-1 max-w-xl text-sm text-ink-2">{reason}</p>
      {onRetry && (
        <Button className="mt-4" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
}

export function Skeleton({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("animate-pulse rounded-sm bg-neutral-100", className)} aria-hidden {...props} />;
}

/** Placeholder rows while a table or list loads. */
export function SkeletonRows({ rows = 5, className }: { rows?: number; className?: string }) {
  return (
    <div className={cn("divide-y divide-line", className)} role="status" aria-label="Loading">
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className="flex items-center gap-4 px-1 py-4">
          <div className="min-w-0 flex-1 space-y-2">
            <Skeleton className="h-3.5 w-2/5" />
            <Skeleton className="h-3 w-1/4" />
          </div>
          <Skeleton className="h-3.5 w-20" />
        </div>
      ))}
    </div>
  );
}

export function PageLoading({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex min-h-64 items-center justify-center text-ink-3">
      <Spinner className="size-6" label={label} />
    </div>
  );
}
