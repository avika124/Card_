import type { Role } from "@/lib/api/types";

export interface NavItem {
  to: string;
  label: string;
  /** Who sees it. Everyone, when left out. */
  roles?: readonly Role[];
  /** A different label for people who only submit ("My submissions"). */
  submitterLabel?: string;
  /** Shows the number of documents waiting for review beside the label. */
  showsQueueCount?: boolean;
}

export interface NavGroup {
  label: string | null;
  items: NavItem[];
}

const REVIEWERS = ["compliance", "legal", "admin"] as const;
const ADMINS = ["admin"] as const;

export const NAVIGATION: NavGroup[] = [
  { label: null, items: [{ to: "/", label: "Dashboard" }] },
  {
    label: "Review",
    items: [
      { to: "/submit", label: "Submit a document" },
      { to: "/queue", label: "Review queue", roles: REVIEWERS, showsQueueCount: true },
      { to: "/submissions", label: "All submissions", submitterLabel: "My submissions" },
      { to: "/reports", label: "Reports", roles: REVIEWERS },
    ],
  },
  {
    label: "Market",
    items: [
      { to: "/pricing/check", label: "Pricing check", roles: REVIEWERS },
      { to: "/pricing/market", label: "Competitor pricing", roles: REVIEWERS },
    ],
  },
  {
    label: "Knowledge",
    items: [
      { to: "/knowledge/regulations", label: "Regulations" },
      { to: "/knowledge/company-memory", label: "Company memory" },
      { to: "/knowledge/monitor", label: "Regulator monitor" },
    ],
  },
  {
    label: "Admin",
    items: [
      { to: "/admin/audit-log", label: "Audit log", roles: REVIEWERS },
      { to: "/admin/users", label: "Users", roles: ADMINS },
      { to: "/admin/settings", label: "Settings", roles: ADMINS },
      { to: "/admin/system", label: "System status", roles: ADMINS },
    ],
  },
];

/** The menu as one role sees it: hidden items removed, empty groups dropped. */
export function navigationFor(role: Role): NavGroup[] {
  return NAVIGATION.map((group) => ({
    label: group.label,
    items: group.items
      .filter((item) => !item.roles || item.roles.includes(role))
      .map((item) => (role === "submitter" && item.submitterLabel ? { ...item, label: item.submitterLabel } : item)),
  })).filter((group) => group.items.length > 0);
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
