import { Search, X } from "lucide-react";
import { Switch as RadixSwitch } from "radix-ui";
import { useId, useRef, useState, type ComponentProps, type DragEvent, type ReactNode } from "react";

import { cn } from "@/lib/cn";

import { Button } from "./button";
import { Input } from "./field";

interface SearchInputProps extends Omit<ComponentProps<"input">, "onChange" | "value" | "type"> {
  value: string;
  onChange: (value: string) => void;
  /** Read out to screen-reader users, since a search box has no visible label. */
  label: string;
}

export function SearchInput({ value, onChange, label, className, ...props }: SearchInputProps) {
  return (
    <div className={cn("relative", className)}>
      <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-ink-3" aria-hidden />
      <Input
        type="search"
        aria-label={label}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="pl-8 [&::-webkit-search-cancel-button]:hidden"
        {...props}
      />
      {value && (
        <button
          type="button"
          aria-label="Clear search"
          onClick={() => onChange("")}
          className="absolute top-1/2 right-2 -translate-y-1/2 rounded-sm p-1 text-ink-3 hover:text-ink"
        >
          <X className="size-3.5" />
        </button>
      )}
    </div>
  );
}

interface FilterTabsProps<T extends string> {
  /** What is being filtered, for screen readers: "Filter by status". */
  label: string;
  value: T;
  onChange: (value: T) => void;
  options: { value: T; label: string; count?: number }[];
  className?: string;
}

/** A row of mutually exclusive filters, each with how many items it holds. The chosen one is underlined in the action colour. */
export function FilterTabs<T extends string>({ label, value, onChange, options, className }: FilterTabsProps<T>) {
  return (
    <div role="group" aria-label={label} className={cn("flex flex-wrap gap-x-4 gap-y-1", className)}>
      {options.map((option) => {
        const active = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(option.value)}
            className={cn(
              "inline-flex h-8 items-center gap-1.5 border-b-2 text-sm transition-colors",
              active ? "border-brand-600 font-semibold text-ink" : "border-transparent text-ink-2 hover:text-ink",
            )}
          >
            {option.label}
            {option.count !== undefined && <span className="tabular font-mono text-2xs font-normal text-ink-3">{option.count}</span>}
          </button>
        );
      })}
    </div>
  );
}

interface SegmentedProps<T extends string> {
  /** What is being switched, for screen readers: "Document view". */
  label: string;
  value: T;
  onChange: (value: T) => void;
  options: { value: T; label: string; disabled?: boolean }[];
  className?: string;
}

/** A small switch between a few views of the same thing. */
export function Segmented<T extends string>({ label, value, onChange, options, className }: SegmentedProps<T>) {
  return (
    <div role="group" aria-label={label} className={cn("inline-flex shrink-0 border border-line-strong", className)}>
      {options.map((option) => {
        const active = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            aria-pressed={active}
            disabled={option.disabled}
            onClick={() => onChange(option.value)}
            className={cn(
              "h-6 border-l border-line-strong px-2.5 text-xs whitespace-nowrap transition-colors -outline-offset-2 first:border-l-0 disabled:cursor-not-allowed disabled:text-ink-disabled",
              active ? "bg-ink font-medium text-white" : "bg-surface text-ink-2 hover:bg-sunken hover:text-ink",
            )}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}

/** A key on the keyboard, shown beside the thing it does. */
export function Kbd({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <kbd aria-hidden className={cn("inline-flex h-4 min-w-4 items-center justify-center border border-current px-1 font-mono text-2xs leading-none font-normal opacity-70", className)}>
      {children}
    </kbd>
  );
}

interface SwitchProps {
  checked: boolean;
  onCheckedChange: (checked: boolean) => void;
  label: ReactNode;
  description?: ReactNode;
  disabled?: boolean;
}

export function Switch({ checked, onCheckedChange, label, description, disabled }: SwitchProps) {
  const id = useId();
  return (
    <div className="flex items-start gap-3">
      <RadixSwitch.Root
        id={id}
        checked={checked}
        onCheckedChange={onCheckedChange}
        disabled={disabled}
        aria-describedby={description ? `${id}-description` : undefined}
        className="mt-0.5 inline-flex h-5 w-9 shrink-0 items-center rounded-full bg-neutral-500 transition-colors data-[state=checked]:bg-brand-600 disabled:opacity-50"
      >
        <RadixSwitch.Thumb className="block size-4 translate-x-0.5 rounded-full bg-white shadow-sm transition-transform data-[state=checked]:translate-x-[18px]" />
      </RadixSwitch.Root>
      <div className="min-w-0">
        <label htmlFor={id} className="text-sm font-medium text-ink">
          {label}
        </label>
        {description && (
          <p id={`${id}-description`} className="mt-0.5 text-xs text-ink-3">
            {description}
          </p>
        )}
      </div>
    </div>
  );
}

interface FileDropProps {
  file: File | null;
  onChange: (file: File | null) => void;
  /** File extensions accepted, e.g. ".pdf,.docx,.txt". */
  accept: string;
  /** Shown under the prompt: "PDF, Word or text, up to 10 MB". */
  hint: string;
  label?: string;
}

/** Choose a file by clicking or by dropping it on the box. */
export function FileDrop({ file, onChange, accept, hint, label = "Document file" }: FileDropProps) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const allowed = accept.split(",").map((extension) => extension.trim().toLowerCase());

  function onDrop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    const dropped = event.dataTransfer.files[0];
    if (dropped && allowed.some((extension) => dropped.name.toLowerCase().endsWith(extension))) onChange(dropped);
  }

  if (file) {
    return (
      <div className="flex items-center gap-3 border border-line bg-surface px-3 py-2">
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium text-ink">{file.name}</p>
          <p className="text-xs text-ink-3">{Math.max(1, Math.round(file.size / 1024)).toLocaleString()} KB</p>
        </div>
        <Button variant="ghost" size="sm" onClick={() => onChange(null)}>
          Remove
        </Button>
      </div>
    );
  }

  return (
    <div
      onDragOver={(event) => {
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={onDrop}
      className={cn(
        "border border-dashed px-4 py-5 transition-colors",
        over ? "border-brand-600 bg-brand-50" : "border-line-strong bg-surface",
      )}
    >
      <p className="text-sm text-ink-2">
        Drop a file here, or{" "}
        <button type="button" className="font-medium text-brand-700 underline decoration-brand-200 underline-offset-2 hover:decoration-brand-700" onClick={() => input.current?.click()}>
          choose a file
        </button>
      </p>
      <p className="mt-1 text-xs text-ink-3">{hint}</p>
      <input
        ref={input}
        type="file"
        accept={accept}
        aria-label={label}
        className="sr-only"
        tabIndex={-1}
        onChange={(event) => onChange(event.target.files?.[0] ?? null)}
      />
    </div>
  );
}
