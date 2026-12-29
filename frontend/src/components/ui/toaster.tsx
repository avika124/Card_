import { CircleAlert, CircleCheck, X } from "lucide-react";
import { Toast as Radix } from "radix-ui";
import { useSyncExternalStore } from "react";

import { cn } from "@/lib/cn";

import { current, dismiss, subscribe } from "./toast";

export function Toaster() {
  const shown = useSyncExternalStore(subscribe, current);
  return (
    <Radix.Provider swipeDirection="right" duration={5000}>
      {shown.map((message) => {
        const Icon = message.kind === "success" ? CircleCheck : CircleAlert;
        return (
          <Radix.Root
            key={message.id}
            // Errors are announced immediately and stay longer.
            type={message.kind === "error" ? "foreground" : "background"}
            duration={message.kind === "error" ? 9000 : 5000}
            onOpenChange={(open) => {
              if (!open) dismiss(message.id);
            }}
            className="flex items-start gap-3 rounded-lg border border-line bg-surface p-4 shadow-md animate-rise-in"
          >
            <Icon
              className={cn("mt-0.5 size-5 shrink-0", message.kind === "success" ? "text-success-500" : "text-danger-500")}
              aria-hidden
            />
            <div className="min-w-0 flex-1">
              <Radix.Title className="text-sm font-medium text-ink">{message.title}</Radix.Title>
              {message.description && (
                <Radix.Description className="mt-0.5 text-13 text-ink-3">{message.description}</Radix.Description>
              )}
            </div>
            <Radix.Close aria-label="Dismiss" className="rounded-sm p-0.5 text-ink-3 hover:text-ink">
              <X className="size-4" />
            </Radix.Close>
          </Radix.Root>
        );
      })}
      <Radix.Viewport className="fixed right-0 bottom-0 z-[60] flex w-full max-w-sm flex-col gap-2 p-4 outline-none" />
    </Radix.Provider>
  );
}
