import { ChevronDown, KeyRound, LogOut, Menu as MenuIcon, X } from "lucide-react";
import { Dialog } from "radix-ui";
import { Suspense, useEffect, useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { PageLoading } from "@/components/ui/feedback";
import { Avatar } from "@/components/ui/layout";
import { Menu, MenuContent, MenuItem, MenuLabel, MenuRadioGroup, MenuRadioItem, MenuSeparator, MenuTrigger } from "@/components/ui/menu";
import { useReturnFocus } from "@/components/ui/use-return-focus";
import { NotificationsMenu } from "@/features/notifications/NotificationsMenu";
import { useAnalytics } from "@/features/submissions/api";
import { useAuth, useUser } from "@/lib/auth";
import { cn } from "@/lib/cn";
import { ROLE_LABEL } from "@/lib/format";
import { getTextSize, setTextSize, TEXT_SIZES, type TextSize } from "@/lib/text-size";

import { Brand } from "./Brand";
import { ErrorBoundary } from "./ErrorBoundary";
import { locate, navigationFor, place, type NavItem } from "./nav";

/** A control on the dark bar. */
const onBar = "text-nav-ink-2 hover:bg-nav-raised hover:text-white active:bg-nav-line";

const hrefOf = (item: NavItem) => (item.pages && item.pages.length > 0 ? (item.pages[0]?.to ?? item.to) : item.to);

function QueueCount({ count }: { count: number }) {
  if (count <= 0) return null;
  return (
    <span className="tabular inline-flex h-4 min-w-4 items-center justify-center bg-nav-line px-1 font-mono text-2xs font-medium text-white">
      {count}
      <span className="sr-only"> waiting for review</span>
    </span>
  );
}

function UserMenu() {
  const user = useUser();
  const { signOut } = useAuth();
  const navigate = useNavigate();
  const [textSize, setSize] = useState<TextSize>(getTextSize);
  return (
    <Menu>
      <MenuTrigger asChild>
        <Button variant="ghost" className={cn("h-11 gap-2 px-2", onBar)}>
          <Avatar name={user.name} className="bg-nav-line text-white" />
          <span className="sr-only">Account menu for </span>
          <span className="max-w-36 truncate text-sm max-xl:sr-only">{user.name}</span>
          <ChevronDown className="hidden xl:block" aria-hidden />
        </Button>
      </MenuTrigger>
      <MenuContent className="w-64">
        <MenuLabel>
          <p className="truncate text-sm font-medium text-ink">{user.name}</p>
          <p className="truncate text-xs text-ink-3">{user.email}</p>
          <p className="mt-1 text-2xs text-ink-3">
            {ROLE_LABEL[user.role]} · {user.company}
          </p>
        </MenuLabel>
        <MenuSeparator />
        <MenuLabel className="pb-0.5 text-2xs font-semibold text-ink-3">Text size</MenuLabel>
        <MenuRadioGroup
          aria-label="Text size"
          value={textSize}
          onValueChange={(value) => {
            setTextSize(value as TextSize);
            setSize(value as TextSize);
          }}
        >
          {TEXT_SIZES.map((size) => (
            // Stays open so the reader can see the change and try another.
            <MenuRadioItem key={size.value} value={size.value} onSelect={(event) => event.preventDefault()}>
              {size.label}
            </MenuRadioItem>
          ))}
        </MenuRadioGroup>
        <MenuSeparator />
        <MenuItem icon={KeyRound} onSelect={() => navigate("/change-password")}>
          Change password
        </MenuItem>
        <MenuItem
          icon={LogOut}
          onSelect={() => {
            signOut();
            navigate("/login");
          }}
        >
          Sign out
        </MenuItem>
      </MenuContent>
    </Menu>
  );
}

/** The frame around every signed-in page: the bar across the top, the pages of the chosen item under it, and the page itself. */
export function AppShell() {
  const user = useUser();
  const { isReviewer } = useAuth();
  const location = useLocation();
  const analytics = useAnalytics();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const returnFocus = useReturnFocus();

  const items = navigationFor(user.role);
  const here = place(location.pathname, user.role);
  const named = locate(location.pathname, user.role);
  const pages = here?.item.pages && here.item.pages.length > 1 ? here.item.pages : null;
  const waiting = isReviewer ? (analytics.data?.pending ?? 0) : 0;
  const title = location.pathname === "/submit" ? "Submit a document" : named?.label;

  useEffect(() => {
    document.title = title ? `${title} · ComplyLine` : "ComplyLine";
  }, [title]);

  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        className="sr-only focus-visible:not-sr-only focus-visible:fixed focus-visible:top-2 focus-visible:left-2 focus-visible:z-[70] focus-visible:bg-surface focus-visible:px-3 focus-visible:py-2 focus-visible:text-sm focus-visible:font-medium focus-visible:shadow-md"
      >
        Skip to content
      </a>

      <header className="sticky top-0 z-30 flex h-11 shrink-0 items-center bg-nav pr-1 pl-2 text-nav-ink lg:pl-4">
        <Button variant="ghost" size="icon" className={cn("mr-1 lg:hidden", onBar)} aria-label="Open menu" onClick={() => setDrawerOpen(true)}>
          <MenuIcon />
        </Button>
        <Link to="/" className="flex h-11 shrink-0 items-center" aria-label="ComplyLine, home">
          <Brand onDark />
        </Link>
        <span className="ml-3 hidden max-w-40 truncate border-l border-nav-line pl-3 text-xs text-nav-ink-2 2xl:block">{user.company}</span>

        <nav aria-label="Main" className="ml-5 hidden h-full min-w-0 lg:flex">
          {items.map((item) => {
            const active = here?.item.to === item.to;
            return (
              <Link
                key={item.to}
                to={hrefOf(item)}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "relative inline-flex h-full shrink-0 items-center gap-1.5 px-3 text-sm whitespace-nowrap transition-colors -outline-offset-2",
                  active
                    ? "bg-nav-raised font-semibold text-white after:absolute after:inset-x-0 after:bottom-0 after:h-[3px] after:bg-brand-500"
                    : "text-nav-ink-2 hover:bg-nav-raised hover:text-white",
                )}
              >
                {item.label}
                {item.showsQueueCount && <QueueCount count={waiting} />}
              </Link>
            );
          })}
        </nav>

        <div className="ml-auto flex h-full shrink-0 items-center gap-0.5">
          {location.pathname !== "/submit" && (
            <Button asChild variant="primary" className="mr-2 hidden sm:inline-flex">
              <Link to="/submit">Submit a document</Link>
            </Button>
          )}
          <NotificationsMenu />
          <UserMenu />
        </div>
      </header>

      <Dialog.Root open={drawerOpen} onOpenChange={setDrawerOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-40 bg-ink/50 animate-fade-in lg:hidden" />
          <Dialog.Content className="fixed inset-y-0 left-0 z-50 flex w-72 max-w-[85vw] flex-col bg-nav text-nav-ink shadow-lg animate-slide-in focus-visible:outline-none lg:hidden" {...returnFocus}>
            <Dialog.Title className="sr-only">Menu</Dialog.Title>
            <Dialog.Description className="sr-only">Main navigation</Dialog.Description>
            <div className="flex h-11 shrink-0 items-center justify-between pr-1 pl-4">
              <Brand onDark />
              <Dialog.Close asChild>
                <Button variant="ghost" size="icon" aria-label="Close menu" className={onBar}>
                  <X />
                </Button>
              </Dialog.Close>
            </div>
            <nav aria-label="Main" className="min-h-0 flex-1 overflow-y-auto border-t border-nav-line py-2">
              <ul>
                {[{ to: "/submit", label: "Submit a document" } as NavItem, ...items].map((item) => {
                  const active = item.to === "/submit" ? location.pathname === "/submit" : here?.item.to === item.to;
                  const open = item.pages && item.pages.length > 1 ? item.pages : null;
                  const row = "flex h-9 items-center gap-2 border-l-[3px] px-4 text-sm -outline-offset-2";
                  const on = "border-brand-500 bg-nav-raised font-semibold text-white";
                  const off = "border-transparent text-nav-ink-2 hover:bg-nav-raised hover:text-white";
                  return (
                    <li key={item.to}>
                      {open ? (
                        <>
                          <p className="px-4 pt-3 pb-1 text-2xs font-semibold tracking-wide text-nav-ink-2 uppercase">{item.label}</p>
                          <ul>
                            {open.map((page) => {
                              const current = active && here?.page?.to === page.to;
                              return (
                                <li key={page.to}>
                                  <Link to={page.to} onClick={() => setDrawerOpen(false)} aria-current={current ? "page" : undefined} className={cn(row, current ? on : off)}>
                                    {page.label}
                                  </Link>
                                </li>
                              );
                            })}
                          </ul>
                        </>
                      ) : (
                        <Link to={hrefOf(item)} onClick={() => setDrawerOpen(false)} aria-current={active ? "page" : undefined} className={cn(row, active ? on : off)}>
                          <span className="min-w-0 flex-1 truncate">{item.label}</span>
                          {item.showsQueueCount && <QueueCount count={waiting} />}
                        </Link>
                      )}
                    </li>
                  );
                })}
              </ul>
            </nav>
            <p className="shrink-0 truncate border-t border-nav-line px-4 py-3 text-xs text-nav-ink-2">{user.company}</p>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      {pages && (
        <nav aria-label={`${here?.item.label} pages`} className="shrink-0 border-b border-line bg-surface">
          <div className="mx-auto flex max-w-[90rem] gap-x-5 overflow-x-auto px-4 lg:px-6">
            {pages.map((page) => {
              const current = here?.page?.to === page.to;
              return (
                <Link
                  key={page.to}
                  to={page.to}
                  aria-current={current ? "page" : undefined}
                  className={cn(
                    "inline-flex h-9 shrink-0 items-center border-b-2 text-sm whitespace-nowrap transition-colors",
                    current ? "border-brand-600 font-semibold text-ink" : "border-transparent text-ink-2 hover:text-ink",
                  )}
                >
                  {page.label}
                </Link>
              );
            })}
          </div>
        </nav>
      )}

      <main id="main" tabIndex={-1} className="flex min-h-0 flex-1 flex-col focus-visible:outline-none">
        <ErrorBoundary key={location.pathname}>
          <Suspense fallback={<PageLoading />}>
            <Outlet />
          </Suspense>
        </ErrorBoundary>
      </main>
    </div>
  );
}
