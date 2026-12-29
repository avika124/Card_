import { screen } from "@testing-library/react";

import { renderApp, reviewer, submitter } from "@/test/render";

import { ProtectedRoute } from "./ProtectedRoute";

const page = (roles?: Parameters<typeof ProtectedRoute>[0]["roles"]) => (
  <ProtectedRoute roles={roles}>
    <p>the page</p>
  </ProtectedRoute>
);

describe("ProtectedRoute", () => {
  it("sends someone who is not signed in to the sign-in page", () => {
    renderApp(page(), { user: null, at: "/reports", path: "/reports" });
    expect(screen.queryByText("the page")).not.toBeInTheDocument();
  });

  it("shows the page to a signed-in user", () => {
    renderApp(page(), { at: "/reports", path: "/reports" });
    expect(screen.getByText("the page")).toBeInTheDocument();
  });

  it("keeps a submitter out of reviewer pages", () => {
    renderApp(page(["compliance", "legal", "admin"]), { user: submitter, at: "/reports", path: "/reports" });
    expect(screen.queryByText("the page")).not.toBeInTheDocument();
  });

  it("allows nothing but the password page until a required password change is done", () => {
    const mustChange = { ...reviewer, must_change_password: true };
    renderApp(page(), { user: mustChange, at: "/reports", path: "/reports" });
    expect(screen.queryByText("the page")).not.toBeInTheDocument();

    renderApp(page(), { user: mustChange, at: "/change-password", path: "/change-password" });
    expect(screen.getByText("the page")).toBeInTheDocument();
  });
});
