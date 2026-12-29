import type { ReactNode } from "react";

import { Brand } from "@/app/Brand";

/** The frame for pages shown before sign-in: the bar, and the form on a plain page. */
export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col bg-sunken">
      <header className="flex h-11 shrink-0 items-center bg-nav px-4">
        <Brand onDark />
      </header>
      <main className="flex flex-1 flex-col items-center px-4 py-10 sm:py-16">
        <div className="w-full max-w-sm border border-line bg-surface p-6">{children}</div>
        <p className="mt-4 max-w-sm text-center text-xs text-ink-3">Decision support for qualified compliance staff. Not legal advice.</p>
      </main>
    </div>
  );
}
