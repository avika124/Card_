import { ChevronDown, FilePlus2, KeyRound, LogOut, Menu as MenuIcon, X } from "lucide-react";
import { Dialog } from "radix-ui";
import { Suspense, useEffect, useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { useReturnFocus } from "@/components/ui/use-return-focus";
import { PageLoading } from "@/components/ui/feedback";
import { Avatar } from "@/components/ui/layout";
import { Menu, MenuContent, MenuItem, MenuLabel, MenuSeparator, MenuTrigger } from "@/components/ui/menu";
import { NotificationsMenu } from "@/features/notifications/NotificationsMenu";
import { useAuth, useUser } from "@/lib/auth";
import { ROLE_LABEL } from "@/lib/format";

import { ErrorBoundary } from "./ErrorBoundary";
import { locate } from "./nav";
import { Sidebar } from "./Sidebar";

function UserMenu() {
  const user = useUser();
  const { signOut } = useAuth();
  const navigate = useNavigate();
  return (
    <Menu>
      <MenuTrigger asChild>
        <Button variant="ghost" className="h-10 gap-2 px-1.5">
          <Avatar name={user.name} />
          <span className="sr-only">Account menu for </span>
          <span className="max-w-40 truncate text-sm font-medium text-ink max-sm:sr-only">{user.name}</span>
          <ChevronDown className="hidden text-ink-3 sm:block" aria-hidden />
        </Button>
      </MenuTrigger>
      <MenuContent className="w-64">
        <MenuLabel>
          <p className="truncate text-sm font-medium text-ink">{user.name}</p>
          <p className="truncate text-13 text-ink-3">{user.email}</p>
          <p className="mt-1 text-xs text-ink-3">
            {ROLE_LABEL[user.role]} · {user.company}
          </p>
        </MenuLabel>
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

/** The frame around every signed-in page: side menu, top bar, and the page itself. */
export function AppShell() {
  const user = useUser();
  const location = useLocation();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const returnFocus = useReturnFocus();
  const here = locate(location.pathname, user.role);

  useEffect(() => {
    document.title = here ? `${here.label} · ComplyLine` : "ComplyLine";
  }, [here?.label]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="min-h-dvh lg:pl-60">
      <a
        href="#main"
        className="sr-only focus-visible:not-sr-only focus-visible:fixed focus-visible:top-2 focus-visible:left-2 focus-visible:z-[70] focus-visible:rounded-md focus-visible:bg-surface focus-visible:px-3 focus-visible:py-2 focus-visible:text-sm focus-visible:font-medium focus-visible:shadow-md"
      >
        Skip to content
      </a>

      <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 lg:block">
        <Sidebar />
      </aside>

      <Dialog.Root open={drawerOpen} onOpenChange={setDrawerOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-40 bg-nav/45 animate-fade-in lg:hidden" />
          <Dialog.Content className="fixed inset-y-0 left-0 z-50 w-72 max-w-[85vw] shadow-lg animate-slide-in focus-visible:outline-none lg:hidden" {...returnFocus}>
            <Dialog.Title className="sr-only">Menu</Dialog.Title>
            <Dialog.Description className="sr-only">Main navigation</Dialog.Description>
            <Sidebar onNavigate={() => setDrawerOpen(false)} />
            <Dialog.Close asChild>
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label="Close menu"
                className="absolute top-3 right-3 text-nav-ink-2 hover:bg-nav-raised hover:text-white"
              >
                <X />
              </Button>
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-line bg-surface/95 px-4 backdrop-blur sm:px-6 lg:px-8">
        <Button variant="ghost" size="icon" className="-ml-2 lg:hidden" aria-label="Open menu" onClick={() => setDrawerOpen(true)}>
          <MenuIcon />
        </Button>
        <p className="min-w-0 flex-1 truncate text-sm text-ink-3" aria-hidden={!here}>
          {here?.group && <span>{here.group} / </span>}
          <span className="font-medium text-ink">{here?.label}</span>
        </p>
        {location.pathname !== "/submit" && (
          <Button asChild variant="primary" size="sm" className="hidden sm:inline-flex">
            <Link to="/submit">
              <FilePlus2 />
              Submit a document
            </Link>
          </Button>
        )}
        <NotificationsMenu />
        <UserMenu />
      </header>

      <main id="main" tabIndex={-1} className="focus-visible:outline-none">
        <ErrorBoundary key={location.pathname}>
          <Suspense fallback={<PageLoading />}>
            <Outlet />
          </Suspense>
        </ErrorBoundary>
      </main>
    </div>
  );
}
