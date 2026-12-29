import { CircleAlert, CircleCheck, Info, RefreshCw, TriangleAlert, type LucideIcon } from "lucide-react";
import type { ComponentProps, ReactNode } from "react";

import { cn } from "@/lib/cn";

import { Button } from "./button";
import { Spinner } from "./spinner";

type CalloutTone = "info" | "success" | "warning" | "danger";

const CALLOUT: Record<CalloutTone, { box: string; icon: string; Icon: LucideIcon }> = {
  info: { box: "border-info-200 bg-info-50", icon: "text-info-500", Icon: Info },
  success: { box: "border-success-200 bg-success-50", icon: "text-success-500", Icon: CircleCheck },
  warning: { box: "border-warning-200 bg-warning-50", icon: "text-warning-500", Icon: TriangleAlert },
  danger: { box: "border-danger-200 bg-danger-50", icon: "text-danger-500", Icon: CircleAlert },
};

interface CalloutProps {
  tone?: CalloutTone;
  title?: ReactNode;
  children?: ReactNode;
  /** A button or link shown at the right. */
  action?: ReactNode;
  className?: string;
}

/** An inline message that stays on the page: a warning, an error, a note. */
export function Callout({ tone = "info", title, children, action, className }: CalloutProps) {
  const { box, icon, Icon } = CALLOUT[tone];
  return (
    <div
      className={cn("flex items-start gap-3 rounded-lg border px-4 py-3", box, className)}
      role={tone === "danger" ? "alert" : undefined}
    >
      <Icon className={cn("mt-0.5 size-4.5 shrink-0", icon)} aria-hidden />
      <div className="min-w-0 flex-1 text-sm text-ink-2">
        {title && <p className="font-medium text-ink">{title}</p>}
        {children && <div className={cn(title && "mt-0.5")}>{children}</div>}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  description?: ReactNode;
  /** What to do about it: usually one primary button. */
  action?: ReactNode;
  className?: string;
}

/** Shown where a list or result would be when there is nothing yet. Says why, and what to do. */
export function EmptyState({ icon: Icon, title, description, action, className }: EmptyStateProps) {
  return (
    <div className={cn("flex flex-col items-center px-6 py-12 text-center", className)}>
      <div className="flex size-11 items-center justify-center rounded-full border border-line bg-neutral-50 text-ink-3">
        <Icon className="size-5" aria-hidden />
      </div>
      <h3 className="mt-4 text-base font-semibold text-ink">{title}</h3>
      {description && <p className="mt-1 max-w-md text-sm text-ink-3">{description}</p>}
      {action && <div className="mt-5 flex flex-wrap justify-center gap-2">{action}</div>}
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
    <div className={cn("flex flex-col items-center px-6 py-12 text-center", className)} role="alert">
      <div className="flex size-11 items-center justify-center rounded-full border border-danger-200 bg-danger-50 text-danger-600">
        <CircleAlert className="size-5" aria-hidden />
      </div>
      <h3 className="mt-4 text-base font-semibold text-ink">Could not load {what}</h3>
      <p className="mt-1 max-w-md text-sm text-ink-3">{reason}</p>
      {onRetry && (
        <Button className="mt-5" onClick={onRetry}>
          <RefreshCw />
          Try again
        </Button>
      )}
    </div>
  );
}

export function Skeleton({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("animate-pulse rounded-md bg-neutral-100", className)} aria-hidden {...props} />;
}

/** Placeholder rows while a table or list loads. */
export function SkeletonRows({ rows = 5, className }: { rows?: number; className?: string }) {
  return (
    <div className={cn("divide-y divide-line", className)} role="status" aria-label="Loading">
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className="flex items-center gap-4 px-5 py-3.5">
          <div className="min-w-0 flex-1 space-y-2">
            <Skeleton className="h-3.5 w-2/5" />
            <Skeleton className="h-3 w-1/4" />
          </div>
          <Skeleton className="h-6 w-20 rounded-full" />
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
