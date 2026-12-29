import { FileCheck2, Landmark, Scale } from "lucide-react";
import type { ReactNode } from "react";

import { Brand } from "@/app/Brand";

const POINTS = [
  { icon: FileCheck2, text: "Every finding cites the rule it comes from." },
  { icon: Scale, text: "Legal limits and prices are checked by fixed rules, not by AI." },
  { icon: Landmark, text: "A qualified person signs off on every decision." },
];

/** The frame for pages shown before sign-in: a brand panel beside the form. */
export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <aside className="relative hidden overflow-hidden bg-nav px-12 py-10 text-nav-ink lg:flex lg:flex-col">
        <Brand onDark />
        <div className="my-auto max-w-md">
          <h2 className="text-3xl font-semibold tracking-tight text-balance text-white">
            Compliance review for credit card communications
          </h2>
          <ul className="mt-8 space-y-4">
            {POINTS.map(({ icon: Icon, text }) => (
              <li key={text} className="flex items-start gap-3 text-base text-nav-ink">
                <span className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-md bg-nav-raised text-brand-200">
                  <Icon className="size-4" aria-hidden />
                </span>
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
