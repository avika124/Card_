import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

import { TooltipProvider } from "@/components/ui/menu";
import { Toaster } from "@/components/ui/toaster";
import type { User } from "@/lib/api/types";
import { AuthContext, REVIEWER_ROLES, type AuthValue } from "@/lib/auth";

export const reviewer: User = {
  id: "u-reviewer",
  org_id: "org-1",
  email: "rev@example.test",
  name: "Riley Reviewer",
  role: "compliance",
  department: "Compliance",
  company: "Example Bank",
  created_at: "2026-01-01T00:00:00+00:00",
  last_login: null,
  is_active: true,
  must_change_password: false,
};

export const submitter: User = { ...reviewer, id: "u-submitter", email: "sub@example.test", name: "Sam Submitter", role: "submitter" };

interface Options {
  user?: User | null;
  /** The address the app is at. */
  at?: string;
  /** The route pattern the element is mounted on, when it reads URL parameters. */
  path?: string;
  /** Replace parts of the session, to watch what a screen asks of it. */
  session?: Partial<AuthValue>;
}

/** Renders a screen the way the app does: signed in, with routing, data fetching and toasts. */
export function renderApp(ui: ReactElement, { user = reviewer, at = "/", path = "*", session }: Options = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  const auth: AuthValue = {
    user,
    loading: false,
    isReviewer: !!user && REVIEWER_ROLES.includes(user.role),
    isAdmin: user?.role === "admin",
    signIn: async () => user!,
    completeSso: async () => user!,
    signOut: () => {},
    setSession: () => {},
    ...session,
  };
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthContext.Provider value={auth}>
        <TooltipProvider>
          <MemoryRouter initialEntries={[at]}>
            <Routes>
              <Route path={path} element={ui} />
              <Route path="*" element={<p>other page: {at}</p>} />
            </Routes>
          </MemoryRouter>
          <Toaster />
        </TooltipProvider>
      </AuthContext.Provider>
    </QueryClientProvider>,
  );
}

type Handler = (request: { method: string; body: unknown; url: URL }) => unknown;

/**
 * Stands in for the API. Keys are "METHOD /path"; a handler returns the JSON reply, or
 * throws `httpError(status, detail)`. Any call without a handler fails the test.
 */
export function mockApi(routes: Record<string, Handler>) {
  const calls: { method: string; path: string; body: unknown }[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const url = new URL(String(input));
    const method = (init.method ?? "GET").toUpperCase();
    const path = url.pathname.replace(/^\/api/, "");
    let body: unknown = init.body;
    if (typeof init.body === "string") body = JSON.parse(init.body);
    calls.push({ method, path, body });
    const handler = routes[`${method} ${path}`];
    if (!handler) throw new Error(`No handler for ${method} ${path}`);
    try {
      return new Response(JSON.stringify(handler({ method, body, url })), { status: 200, headers: { "content-type": "application/json" } });
    } catch (error) {
      if (error instanceof HttpError) {
        return new Response(JSON.stringify({ detail: error.detail }), { status: error.status, headers: { "content-type": "application/json" } });
      }
      throw error;
    }
  });
  vi.stubGlobal("fetch", fetchMock);
  return calls;
}

class HttpError extends Error {
  constructor(readonly status: number, readonly detail: string) {
    super(detail);
  }
}
export const httpError = (status: number, detail: string) => new HttpError(status, detail);
