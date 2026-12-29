import { Bell } from "lucide-react";

import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/menu";
import { cn } from "@/lib/cn";
import { formatRelative } from "@/lib/format";

import { useMarkNotificationsRead, useNotifications } from "./api";

export function NotificationsMenu() {
  const notifications = useNotifications();
  const markRead = useMarkNotificationsRead();
  const items = notifications.data ?? [];
  const unread = items.filter((item) => !item.is_read).length;

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          className="relative size-11 text-nav-ink-2 hover:bg-nav-raised hover:text-white active:bg-nav-line"
          aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        >
          <Bell />
          {unread > 0 && (
            <span className="absolute top-2.5 right-2.5 size-2 rounded-full bg-danger-500 ring-2 ring-nav" aria-hidden />
          )}
        </Button>
      </PopoverTrigger>
      <PopoverContent className="flex max-h-[min(32rem,calc(100dvh-5rem))] w-[min(24rem,calc(100vw-1.5rem))] flex-col">
        <div className="flex items-center justify-between gap-3 border-b border-line px-3 py-2">
          <h2 className="text-sm font-semibold text-ink">Notifications</h2>
          {unread > 0 && (
            <Button variant="link" size="sm" loading={markRead.isPending} onClick={() => markRead.mutate()}>
              Mark all as read
            </Button>
          )}
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto" tabIndex={0} role="region" aria-label="Notification list">
          {notifications.isPending ? (
            <SkeletonRows rows={3} className="px-3" />
          ) : notifications.isError ? (
            <ErrorState what="notifications" error={notifications.error} onRetry={() => notifications.refetch()} className="px-4 py-6" />
          ) : items.length === 0 ? (
            <EmptyState title="Nothing new" description="Decisions and new submissions will appear here." className="px-4 py-6" />
          ) : (
            <ul className="divide-y divide-line">
              {items.slice(0, 20).map((item) => (
                <li key={item.id} className="flex gap-3 px-4 py-3">
                  <span
                    className={cn("mt-1.5 size-2 shrink-0", item.is_read ? "bg-transparent" : "bg-brand-600")}
                    aria-hidden
                  />
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-ink">
                      {item.title}
                      {!item.is_read && <span className="sr-only"> (unread)</span>}
                    </p>
                    <p className="mt-0.5 line-clamp-2 text-xs text-ink-3">{item.message}</p>
                    <p className="mt-1 text-2xs text-ink-3">{formatRelative(item.created_at)}</p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </PopoverContent>
    </Popover>
  );
}
