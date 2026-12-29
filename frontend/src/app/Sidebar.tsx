import { NavLink } from "react-router-dom";

import { useAnalytics } from "@/features/submissions/api";
import { useAuth, useUser } from "@/lib/auth";
import { cn } from "@/lib/cn";

import { Brand } from "./Brand";
import { navigationFor } from "./nav";

/** The main menu. Rendered in the fixed side column and again inside the drawer on small screens. */
export function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const user = useUser();
  const { isReviewer } = useAuth();
  const analytics = useAnalytics();
  const waiting = isReviewer ? (analytics.data?.pending ?? 0) : 0;

  return (
    <div className="flex h-full flex-col bg-nav text-nav-ink">
      <div className="flex h-14 shrink-0 items-center px-5">
        <Brand onDark />
      </div>
      <nav aria-label="Main" className="min-h-0 flex-1 overflow-y-auto px-3 pt-2 pb-4">
        {navigationFor(user.role).map((group, index) => (
          <div key={group.label ?? index} className={cn(index > 0 && "mt-5")}>
            {group.label && (
              <h2 className="px-2.5 pb-1.5 text-[0.6875rem] font-semibold tracking-wider text-nav-ink-2 uppercase">
                {group.label}
              </h2>
            )}
            <ul className="space-y-0.5">
              {group.items.map((item) => (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    end={item.to === "/"}
                    onClick={onNavigate}
                    className={({ isActive }) =>
                      cn(
                        "flex h-9 items-center gap-2.5 rounded-md px-2.5 text-sm font-medium transition-colors focus-visible:outline-white",
                        isActive
                          ? "bg-nav-raised text-white"
                          : "text-nav-ink-2 hover:bg-nav-raised/60 hover:text-white",
                      )
                    }
                  >
                    <item.icon className="size-4 shrink-0" aria-hidden />
                    <span className="min-w-0 flex-1 truncate">{item.label}</span>
                    {item.showsQueueCount && waiting > 0 && (
                      <span className="tabular rounded-full bg-brand-500 px-1.5 text-xs font-semibold text-white">
                        {waiting}
                        <span className="sr-only"> waiting for review</span>
                      </span>
                    )}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>
      <div className="shrink-0 border-t border-nav-line px-5 py-3">
        <p className="truncate text-13 font-medium text-nav-ink">{user.company}</p>
        <p className="text-xs text-nav-ink-2">Credit card compliance</p>
      </div>
    </div>
  );
}
