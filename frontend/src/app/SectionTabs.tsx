import type { ReactNode } from "react";
import { Navigate, NavLink, Outlet } from "react-router-dom";

import { Page } from "@/components/ui/layout";
import { useUser } from "@/lib/auth";
import { cn } from "@/lib/cn";

import { tabsFor, type PageTab } from "./nav";

/**
 * A menu item that holds several pages: one title, the pages as a row of links under it,
 * and the chosen page beneath. Someone who may open only one of the pages sees just that
 * page, under its own name.
 */
export function SectionTabs({ title, tabs }: { title: string; tabs: PageTab[] }) {
  const user = useUser();
  const allowed = tabsFor(tabs, user.role);
  const only = allowed.length === 1 ? allowed[0] : undefined;
  return (
    <Page>
      <h1 className="font-serif text-2xl font-semibold tracking-tight text-ink">{only ? only.label : title}</h1>
      {!only && (
        <nav aria-label={`${title} pages`} className="mt-3 flex gap-x-6 overflow-x-auto border-b border-line">
          {allowed.map((tab) => (
            <NavLink
              key={tab.to}
              to={tab.to}
              className={({ isActive }) =>
                cn(
                  "-mb-px inline-flex h-10 shrink-0 items-center border-b-2 text-sm transition-colors",
                  isActive ? "border-ink font-semibold text-ink" : "border-transparent text-ink-2 hover:text-ink",
                )
              }
            >
              {tab.label}
            </NavLink>
          ))}
        </nav>
      )}
      <div className="mt-6">
        <Outlet />
      </div>
    </Page>
  );
}

/** The first page of a section that this person may open. */
export function FirstTab({ tabs }: { tabs: PageTab[] }) {
  const user = useUser();
  const first = tabsFor(tabs, user.role)[0];
  return <Navigate to={first?.to ?? "/"} replace />;
}

/** The introduction of a page inside a section: one sentence, and what can be done here. */
export function TabIntro({ children, actions }: { children: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-8 flex flex-wrap items-start justify-between gap-x-8 gap-y-3">
      <p className="max-w-2xl min-w-0 flex-1 basis-80 text-sm text-ink-2">{children}</p>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
