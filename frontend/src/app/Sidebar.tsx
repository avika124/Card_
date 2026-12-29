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
    <div className="flex h-full flex-col border-r border-line bg-canvas text-ink">
      <div className="flex h-14 shrink-0 items-center px-6">
        <Brand />
      </div>
      <nav aria-label="Main" className="min-h-0 flex-1 overflow-y-auto px-3 pt-3 pb-4">
        {navigationFor(user.role).map((group, index) => (
          <div key={group.label ?? index} className={cn(index > 0 && "mt-6")}>
            {group.label && <h2 className="px-3 pb-1 text-13 text-ink-3">{group.label}</h2>}
            <ul>
              {group.items.map((item) => (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    end={item.to === "/"}
                    onClick={onNavigate}
                    className={({ isActive }) =>
                      cn(
                        "flex h-8 items-center gap-2 border-l-2 px-3 text-sm transition-colors",
                        isActive
                          ? "border-brand-600 bg-sunken font-semibold text-ink"
                          : "border-transparent text-ink-2 hover:bg-sunken/60 hover:text-ink",
                      )
                    }
                  >
                    <span className="min-w-0 flex-1 truncate">{item.label}</span>
                    {item.showsQueueCount && waiting > 0 && (
                      <span className="tabular text-13 font-semibold text-ink">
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
      <div className="shrink-0 border-t border-line px-6 py-3">
        <p className="truncate text-13 font-medium text-ink">{user.company}</p>
        <p className="text-xs text-ink-3">Credit card compliance</p>
      </div>
    </div>
  );
}
