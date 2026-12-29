import type { Role } from "@/lib/api/types";

export interface NavItem {
  to: string;
  label: string;
  /** Who sees it. Everyone, when left out. */
  roles?: readonly Role[];
  /** A different label for some roles: a submitter's list is "My submissions". */
  labelFor?: Partial<Record<Role, string>>;
  /** Shows the number of documents waiting for review beside the label. */
  showsQueueCount?: boolean;
}

export interface NavGroup {
  label: string | null;
  items: NavItem[];
}

const REVIEWERS = ["compliance", "legal", "admin"] as const;

export const NAVIGATION: NavGroup[] = [
  { label: null, items: [{ to: "/", label: "Dashboard" }] },
  {
    label: "Review",
    items: [
      { to: "/submit", label: "Submit a document" },
      { to: "/queue", label: "Review queue", roles: REVIEWERS, showsQueueCount: true },
      { to: "/submissions", label: "All submissions", labelFor: { submitter: "My submissions" } },
      { to: "/reports", label: "Reports", roles: REVIEWERS },
    ],
  },
  {
    label: "Build",
    items: [
      { to: "/offers", label: "Offer builder" },
      { to: "/offers/template", label: "Offer template" },
    ],
  },
  {
    label: "Market",
    items: [
      { to: "/pricing/check", label: "Pricing check", roles: REVIEWERS },
      // What issuers publish is useful to the people writing offers too, so everyone sees these two.
      { to: "/market/pricing", label: "Industry pricing" },
      { to: "/market/wording", label: "Industry wording" },
    ],
  },
  {
    label: "Reference",
    items: [
      { to: "/library", label: "Library" },
      // Reviewers who are not administrators see one page of Settings: the audit log.
      { to: "/settings", label: "Settings", roles: REVIEWERS, labelFor: { compliance: "Audit log", legal: "Audit log" } },
    ],
  },
];

/** The menu as one role sees it: hidden items removed, empty groups dropped. */
export function navigationFor(role: Role): NavGroup[] {
  return NAVIGATION.map((group) => ({
    label: group.label,
    items: group.items
      .filter((item) => !item.roles || item.roles.includes(role))
      .map((item) => (item.labelFor?.[role] ? { ...item, label: item.labelFor[role] } : item)),
  })).filter((group) => group.items.length > 0);
}

export interface PageTab {
  to: string;
  label: string;
  roles?: readonly Role[];
}

/** The pages inside Library. */
export const LIBRARY_TABS: PageTab[] = [
  { to: "/library/regulations", label: "Regulations" },
  { to: "/library/company-memory", label: "Company memory" },
  { to: "/library/monitor", label: "Regulator monitor" },
];

/** The pages inside Settings. */
export const SETTINGS_TABS: PageTab[] = [
  { to: "/settings/people", label: "People", roles: ["admin"] },
  { to: "/settings/organisation", label: "Organisation", roles: ["admin"] },
  { to: "/settings/security", label: "Sign-in and security", roles: ["admin"] },
  { to: "/settings/market-sources", label: "Market sources", roles: ["admin"] },
  { to: "/settings/system", label: "System status", roles: ["admin"] },
  { to: "/settings/audit-log", label: "Audit log", roles: REVIEWERS },
];

export function tabsFor(tabs: PageTab[], role: Role): PageTab[] {
  return tabs.filter((tab) => !tab.roles || tab.roles.includes(role));
}

/** "Review / Review queue" for the page at this path, for the top bar. */
export function locate(pathname: string, role: Role): { group: string | null; label: string } | null {
  let best: { group: string | null; label: string; length: number } | null = null;
  for (const group of navigationFor(role)) {
    for (const item of group.items) {
      const matches = item.to === "/" ? pathname === "/" : pathname === item.to || pathname.startsWith(`${item.to}/`);
      if (matches && (!best || item.to.length > best.length)) {
        best = { group: group.label, label: item.label, length: item.to.length };
      }
    }
  }
  return best && { group: best.group, label: best.label };
}
