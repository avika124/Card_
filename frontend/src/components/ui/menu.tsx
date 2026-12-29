import type { LucideIcon } from "lucide-react";
import { DropdownMenu as Radix, Popover as RadixPopover, Tooltip as RadixTooltip } from "radix-ui";
import type { ComponentProps, ReactNode } from "react";

import { cn } from "@/lib/cn";

const floating =
  "z-50 border border-line bg-surface shadow-md animate-rise-in focus-visible:outline-none";

/**
 * A menu that opens from a button. It does not lock the page behind it: locking hides the
 * rest of the page from assistive technology while it still holds things that can take focus.
 */
export function Menu(props: ComponentProps<typeof Radix.Root>) {
  return <Radix.Root modal={false} {...props} />;
}
export const MenuTrigger = Radix.Trigger;

export function MenuContent({ className, align = "end", ...props }: ComponentProps<typeof Radix.Content>) {
  return (
    <Radix.Portal>
      <Radix.Content align={align} sideOffset={2} className={cn(floating, "min-w-48 py-1", className)} {...props} />
    </Radix.Portal>
  );
}

interface MenuItemProps extends ComponentProps<typeof Radix.Item> {
  icon?: LucideIcon;
  destructive?: boolean;
}

export function MenuItem({ icon: Icon, destructive, className, children, ...props }: MenuItemProps) {
  return (
    <Radix.Item
      className={cn(
        "flex h-8 cursor-pointer items-center gap-2.5 px-3 text-sm outline-none select-none data-[disabled]:pointer-events-none data-[disabled]:opacity-50",
        destructive
          ? "text-danger-700 data-[highlighted]:bg-danger-50"
          : "text-ink-2 data-[highlighted]:bg-neutral-100 data-[highlighted]:text-ink",
        className,
      )}
      {...props}
    >
      {Icon && <Icon className="size-4 shrink-0" aria-hidden />}
      {children}
    </Radix.Item>
  );
}

export function MenuLabel({ className, ...props }: ComponentProps<typeof Radix.Label>) {
  return <Radix.Label className={cn("px-3 py-2", className)} {...props} />;
}

export function MenuSeparator() {
  return <Radix.Separator className="my-1 h-px bg-line" />;
}

export const Popover = RadixPopover.Root;
export const PopoverTrigger = RadixPopover.Trigger;
export const PopoverClose = RadixPopover.Close;

export function PopoverContent({ className, align = "end", ...props }: ComponentProps<typeof RadixPopover.Content>) {
  return (
    <RadixPopover.Portal>
      <RadixPopover.Content align={align} sideOffset={2} className={cn(floating, className)} {...props} />
    </RadixPopover.Portal>
  );
}

/** A short hint on hover or keyboard focus. Never the only place a fact is shown. */
export function Tooltip({ label, children }: { label: ReactNode; children: ReactNode }) {
  return (
    <RadixTooltip.Root>
      <RadixTooltip.Trigger asChild>{children}</RadixTooltip.Trigger>
      <RadixTooltip.Portal>
        <RadixTooltip.Content
          sideOffset={6}
          className="z-50 max-w-xs bg-nav px-2 py-1 text-xs text-white shadow-md animate-fade-in"
        >
          {label}
        </RadixTooltip.Content>
      </RadixTooltip.Portal>
    </RadixTooltip.Root>
  );
}

export const TooltipProvider = RadixTooltip.Provider;
