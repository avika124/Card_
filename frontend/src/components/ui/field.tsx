import { ChevronDown } from "lucide-react";
import { cloneElement, isValidElement, useId, type ComponentProps, type ReactElement, type ReactNode } from "react";

import { cn } from "@/lib/cn";

const control =
  "w-full rounded-md border border-line-strong bg-surface px-3 text-sm text-ink shadow-xs transition-colors placeholder:text-ink-disabled hover:border-neutral-500 focus-visible:border-brand-500 focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-brand-200 disabled:cursor-not-allowed disabled:bg-sunken disabled:text-ink-disabled aria-invalid:border-danger-500 aria-invalid:focus-visible:outline-danger-200";

export function Input({ className, ...props }: ComponentProps<"input">) {
  return <input className={cn(control, "h-9", className)} {...props} />;
}

export function Textarea({ className, ...props }: ComponentProps<"textarea">) {
  return <textarea className={cn(control, "min-h-24 py-2 leading-relaxed", className)} {...props} />;
}

export function Select({ className, children, ...props }: ComponentProps<"select">) {
  return (
    <div className="relative">
      <select className={cn(control, "h-9 appearance-none pr-9", className)} {...props}>
        {children}
      </select>
      <ChevronDown className="pointer-events-none absolute top-1/2 right-3 size-4 -translate-y-1/2 text-ink-3" aria-hidden />
    </div>
  );
}

export function Checkbox({ className, ...props }: Omit<ComponentProps<"input">, "type">) {
  return (
    <input
      type="checkbox"
      className={cn("size-4 shrink-0 rounded-sm border-line-strong accent-brand-600", className)}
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
    <div className={cn("flex flex-col gap-1.5", className)}>
      <label htmlFor={controlId} className="text-13 font-medium text-ink">
        {label}
        {optional && <span className="ml-1.5 font-normal text-ink-3">Optional</span>}
      </label>
      {isValidElement(children)
        ? cloneElement(children, { id: controlId, "aria-describedby": noteId, "aria-invalid": error ? true : undefined })
        : children}
      {note && (
        <p id={noteId} className={cn("text-13", error ? "text-danger-700" : "text-ink-3")} role={error ? "alert" : undefined}>
          {note}
        </p>
      )}
    </div>
  );
}
