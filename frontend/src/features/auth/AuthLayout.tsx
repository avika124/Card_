import type { ReactNode } from "react";

import { Brand } from "@/app/Brand";

const POINTS = [
  "Every finding cites the rule it comes from.",
  "Legal limits and prices are checked by fixed rules, not by AI.",
  "A qualified person signs off on every decision.",
];

/** The frame for pages shown before sign-in: a brand panel beside the form. */
export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <aside className="hidden bg-nav px-14 py-10 text-nav-ink lg:flex lg:flex-col">
        <Brand onDark />
        <div className="my-auto max-w-md">
          <h2 className="font-serif text-3xl leading-tight font-semibold tracking-tight text-balance text-white">
            Compliance review for credit card communications
          </h2>
          <ul className="mt-8 border-t border-nav-line">
            {POINTS.map((text) => (
              <li key={text} className="border-b border-nav-line py-3.5 text-base text-nav-ink">
                {text}
              </li>
            ))}
          </ul>
        </div>
        <p className="text-13 text-nav-ink-2">Decision support for qualified compliance staff. Not legal advice.</p>
      </aside>
      <main className="flex flex-col items-center justify-center bg-surface px-6 py-10">
        <div className="w-full max-w-sm">
          <Brand className="mb-10 lg:hidden" />
          {children}
        </div>
      </main>
    </div>
  );
}
