import type { Role } from "@/lib/api/types";

export interface PageTab {
  to: string;
  label: string;
  roles?: readonly Role[];
}

export interface NavItem {
  /** Where the item leads. For an item with pages beneath it, the first page this person may open. */
  to: string;
  label: string;
  /** Who sees it. Everyone, when left out. */
  roles?: readonly Role[];
  /** A different label for some roles: a submitter's list is "My submissions". */
  labelFor?: Partial<Record<Role, string>>;
  /** Shows the number of documents waiting for review beside the label. */
  showsQueueCount?: boolean;
  /** The pages inside this item, shown as a second row under the bar. */
  pages?: PageTab[];
}

const REVIEWERS = ["compliance", "legal", "admin"] as const;

/** The pages inside Offers. */
export const OFFER_TABS: PageTab[] = [
  { to: "/offers", label: "Offer builder" },
  { to: "/offers/template", label: "Offer template" },
];

/** The pages inside Market. What issuers publish is useful to the people writing offers too, so everyone sees the first two. */
export const MARKET_TABS: PageTab[] = [
  { to: "/market/pricing", label: "Industry pricing" },
  { to: "/market/wording", label: "Industry wording" },
  { to: "/pricing/check", label: "Pricing check", roles: REVIEWERS },
];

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
  { to: "/settings/accuracy", label: "Accuracy check", roles: REVIEWERS },
];

/** The bar across the top, left to right. */
export const NAVIGATION: NavItem[] = [
  { to: "/", label: "Home" },
  { to: "/queue", label: "Review", roles: REVIEWERS, showsQueueCount: true },
  { to: "/submissions", label: "Submissions", labelFor: { submitter: "My submissions" } },
  { to: "/offers", label: "Offers", pages: OFFER_TABS },
  { to: "/market/pricing", label: "Market", pages: MARKET_TABS },
  { to: "/library", label: "Library", pages: LIBRARY_TABS },
  { to: "/reports", label: "Reports", roles: REVIEWERS },
  // Reviewers who are not administrators see one page of Settings: the audit log.
  { to: "/settings", label: "Settings", roles: REVIEWERS, labelFor: { compliance: "Records", legal: "Records" }, pages: SETTINGS_TABS },
];

export function tabsFor(tabs: PageTab[], role: Role): PageTab[] {
  return tabs.filter((tab) => !tab.roles || tab.roles.includes(role));
}

/** The bar as one role sees it: hidden items removed, each item's pages cut down to the ones this role may open. */
export function navigationFor(role: Role): NavItem[] {
  return NAVIGATION.filter((item) => !item.roles || item.roles.includes(role)).map((item) => ({
    ...item,
    label: item.labelFor?.[role] ?? item.label,
    pages: item.pages && tabsFor(item.pages, role),
  }));
}

const under = (pathname: string, to: string) => (to === "/" ? pathname === "/" : pathname === to || pathname.startsWith(`${to}/`));

export interface Place {
  /** The item in the bar. */
  item: NavItem;
  /** The page inside it, when the item has pages. */
  page: PageTab | null;
}

/** Which item of the bar, and which page inside it, an address belongs to. The longest matching address wins. */
export function place(pathname: string, role: Role): Place | null {
  let best: (Place & { length: number }) | null = null;
  for (const item of navigationFor(role)) {
    const candidates: { to: string; page: PageTab | null }[] = [{ to: item.to, page: null }, ...(item.pages ?? []).map((page) => ({ to: page.to, page }))];
    for (const candidate of candidates) {
      if (under(pathname, candidate.to) && (!best || candidate.to.length > best.length || (candidate.to.length === best.length && candidate.page && !best.page))) {
        best = { item, page: candidate.page, length: candidate.to.length };
      }
    }
  }
  return best && { item: best.item, page: best.page };
}

/** "Market / Industry wording" for the page at this address, for the browser tab. */
export function locate(pathname: string, role: Role): { group: string | null; label: string } | null {
  const here = place(pathname, role);
  if (!here) return null;
  const pages = here.item.pages ?? [];
  // An item with a single page for this person is known by that page's name alone.
  if (here.page && pages.length > 1) return { group: here.item.label, label: here.page.label };
  return { group: null, label: here.item.label };
}
