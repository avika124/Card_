import { ChevronDown } from "lucide-react";
import { cloneElement, isValidElement, useId, type ComponentProps, type ReactElement, type ReactNode } from "react";

import { cn } from "@/lib/cn";

const control =
  "w-full border border-line-strong bg-surface px-2.5 text-sm text-ink transition-colors placeholder:text-ink-disabled hover:border-ink-2 focus-visible:border-brand-600 focus-visible:outline-2 focus-visible:-outline-offset-1 focus-visible:outline-brand-600 disabled:cursor-not-allowed disabled:bg-sunken disabled:text-ink-disabled aria-invalid:border-danger-600 aria-invalid:focus-visible:outline-danger-600";

export function Input({ className, ...props }: ComponentProps<"input">) {
  return <input className={cn(control, "h-8", className)} {...props} />;
}

export function Textarea({ className, ...props }: ComponentProps<"textarea">) {
  return <textarea className={cn(control, "min-h-20 py-1.5 leading-relaxed", className)} {...props} />;
}

export function Select({ className, children, ...props }: ComponentProps<"select">) {
  return (
    <div className="relative">
      <select className={cn(control, "h-8 appearance-none pr-8", className)} {...props}>
        {children}
      </select>
      <ChevronDown className="pointer-events-none absolute top-1/2 right-2.5 size-4 -translate-y-1/2 text-ink-3" aria-hidden />
    </div>
  );
}

export function Checkbox({ className, ...props }: Omit<ComponentProps<"input">, "type">) {
  return (
    <input
      type="checkbox"
      className={cn("size-4 shrink-0 border-line-strong accent-brand-600", className)}
      {...props}
    />
  );
}

interface FieldProps {
  label: ReactNode;
  /** Help shown under the control. */
  hint?: ReactNode;
  /** A problem with the value; replaces the hint and marks the control invalid. */
  error?: ReactNode;
  /** Marks the label "Optional" instead of leaving people to guess. */
  optional?: boolean;
  className?: string;
  /** Exactly one control (Input, Textarea, Select). It is wired to the label, hint and error. */
  children: ReactElement<{ id?: string; "aria-describedby"?: string; "aria-invalid"?: boolean }>;
}

/** A labelled form control with its help text and error wired up for screen readers. */
export function Field({ label, hint, error, optional, className, children }: FieldProps) {
  const id = useId();
  const controlId = children.props.id ?? id;
  const note = error ?? hint;
  const noteId = note ? `${controlId}-note` : undefined;
  return (
    <div className={cn("flex flex-col gap-1", className)}>
      <label htmlFor={controlId} className="text-xs font-medium text-ink">
        {label}
        {optional && <span className="ml-1.5 font-normal text-ink-3">Optional</span>}
      </label>
      {isValidElement(children)
        ? cloneElement(children, { id: controlId, "aria-describedby": noteId, "aria-invalid": error ? true : undefined })
        : children}
      {note && (
        <p id={noteId} className={cn("text-xs", error ? "text-danger-700" : "text-ink-3")} role={error ? "alert" : undefined}>
          {note}
        </p>
      )}
    </div>
  );
}
