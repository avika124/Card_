import type { ReactNode } from "react";
import { Navigate, Outlet, useLocation } from "react-router-dom";

import { Page } from "@/components/ui/layout";
import { useUser } from "@/lib/auth";

import { tabsFor, type PageTab } from "./nav";

/**
 * A bar item that holds several pages. The pages themselves are the second row of the bar
 * (see AppShell); this is the frame around the chosen one: its name, then the page.
 */
export function SectionTabs({ title, tabs }: { title: string; tabs: PageTab[] }) {
  const user = useUser();
  const { pathname } = useLocation();
  const current = tabsFor(tabs, user.role).find((tab) => pathname === tab.to || pathname.startsWith(`${tab.to}/`));
  return (
    <Page>
      <h1 className="text-xl font-semibold text-ink">{current?.label ?? title}</h1>
      <div className="mt-3">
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

/** The line under a page's name: one sentence on what the page holds, and what can be done here. */
export function TabIntro({ children, actions }: { children: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-start justify-between gap-x-8 gap-y-2">
      <p className="max-w-3xl min-w-0 flex-1 basis-80 text-sm text-ink-3">{children}</p>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
