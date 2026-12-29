import {
  Activity,
  BadgeDollarSign,
  BookOpenText,
  Building2,
  ChartColumn,
  FilePlus2,
  Files,
  Inbox,
  Landmark,
  LayoutDashboard,
  Radar,
  ScrollText,
  Settings,
  Users,
  type LucideIcon,
} from "lucide-react";

import type { Role } from "@/lib/api/types";

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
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
  { label: null, items: [{ to: "/", label: "Dashboard", icon: LayoutDashboard }] },
  {
    label: "Review",
    items: [
      { to: "/submit", label: "Submit a document", icon: FilePlus2 },
      { to: "/queue", label: "Review queue", icon: Inbox, roles: REVIEWERS, showsQueueCount: true },
      { to: "/submissions", label: "All submissions", submitterLabel: "My submissions", icon: Files },
      { to: "/reports", label: "Reports", icon: ChartColumn, roles: REVIEWERS },
    ],
  },
  {
    label: "Market",
    items: [
      { to: "/pricing/check", label: "Pricing check", icon: BadgeDollarSign, roles: REVIEWERS },
      { to: "/pricing/market", label: "Competitor pricing", icon: Landmark, roles: REVIEWERS },
    ],
  },
  {
    label: "Knowledge",
    items: [
      { to: "/knowledge/regulations", label: "Regulations", icon: BookOpenText },
      { to: "/knowledge/company-memory", label: "Company memory", icon: Building2 },
      { to: "/knowledge/monitor", label: "Regulator monitor", icon: Radar },
    ],
  },
  {
    label: "Admin",
    items: [
      { to: "/admin/audit-log", label: "Audit log", icon: ScrollText, roles: REVIEWERS },
      { to: "/admin/users", label: "Users", icon: Users, roles: ADMINS },
      { to: "/admin/settings", label: "Settings", icon: Settings, roles: ADMINS },
      { to: "/admin/system", label: "System status", icon: Activity, roles: ADMINS },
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
