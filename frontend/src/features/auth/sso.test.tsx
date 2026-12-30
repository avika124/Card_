import { fireEvent, screen, waitFor } from "@testing-library/react";

import { browser } from "@/lib/browser";
import { httpError, mockApi, renderApp, reviewer } from "@/test/render";

import LoginPage from "./LoginPage";
import SsoReturnPage from "./SsoReturnPage";

afterEach(() => {
  window.history.replaceState(null, "", "/");
});

describe("Company sign-in from the sign-in page", () => {
  it("sends the browser to the provider for the address typed", async () => {
    const goTo = vi.spyOn(browser, "goTo").mockImplementation(() => {});
    const calls = mockApi({ "POST /auth/sso/start": () => ({ url: "https://login.bank.example/authorize?state=abc" }) });
    renderApp(<LoginPage />, { user: null, at: "/login" });
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: " pat@bank.example " } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in with your company account" }));
    await waitFor(() => expect(goTo).toHaveBeenCalledWith("https://login.bank.example/authorize?state=abc"));
    // Only the hash of the value this tab keeps is sent; the value itself stays here until the sign-in returns.
    expect(calls[0]?.body).toEqual({ email: "pat@bank.example", browser_key_hash: expect.stringMatching(/^[0-9a-f]{64}$/) });
    expect(window.sessionStorage.getItem("complyline.ssoKey")).toMatch(/^[0-9a-f]{64}$/);
  });

  it("asks for the email first, and passes on the server's answer when there is no company sign-in", async () => {
    const goTo = vi.spyOn(browser, "goTo").mockImplementation(() => {});
    const calls = mockApi({
      "POST /auth/sso/start": () => {
        throw httpError(404, "No company sign-in is set up for that email address. Sign in with your password, or ask your administrator.");
      },
    });
    renderApp(<LoginPage />, { user: null, at: "/login" });
    fireEvent.click(screen.getByRole("button", { name: "Sign in with your company account" }));
    expect(await screen.findByText("Enter your work email first, then choose company sign-in.")).toBeInTheDocument();
    expect(calls).toHaveLength(0);
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "pat@elsewhere.example" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in with your company account" }));
    expect(await screen.findByText(/No company sign-in is set up for that email address/)).toBeInTheDocument();
    expect(goTo).not.toHaveBeenCalled();
  });
});

describe("Coming back from the provider", () => {
  it("swaps the one-time code for a session, once, and takes it out of the address", async () => {
    window.history.replaceState(null, "", "/sso#code=one-time-code");
    const completeSso = vi.fn(async () => reviewer);
    renderApp(<SsoReturnPage />, { user: null, at: "/sso", path: "/sso", session: { completeSso } });
    await waitFor(() => expect(completeSso).toHaveBeenCalledWith("one-time-code"));
    expect(completeSso).toHaveBeenCalledTimes(1);
    expect(window.location.hash).toBe("");
  });

  it("shows why a sign-in did not complete", async () => {
    window.history.replaceState(null, "", "/sso#error=" + encodeURIComponent("bank.example addresses do not sign in through this provider."));
    const completeSso = vi.fn(async () => reviewer);
    renderApp(<SsoReturnPage />, { user: null, at: "/sso", path: "/sso", session: { completeSso } });
    expect(await screen.findByRole("heading", { name: "Sign-in did not complete" })).toBeInTheDocument();
    expect(screen.getByText("bank.example addresses do not sign in through this provider.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to sign in" })).toHaveAttribute("href", "/login");
    expect(completeSso).not.toHaveBeenCalled();
    expect(window.location.hash).toBe("");
  });

  it("shows the server's reason when the code is refused, and treats a bare address as incomplete", async () => {
    window.history.replaceState(null, "", "/sso#code=used-already");
    const completeSso = vi.fn(async () => {
      throw new Error("That sign-in could not be completed. Start again.");
    });
    const first = renderApp(<SsoReturnPage />, { user: null, at: "/sso", path: "/sso", session: { completeSso } });
    expect(await screen.findByText("That sign-in could not be completed. Start again.")).toBeInTheDocument();
    first.unmount();
    window.history.replaceState(null, "", "/sso");
    renderApp(<SsoReturnPage />, { user: null, at: "/sso", path: "/sso" });
    expect(await screen.findByText("That sign-in link is not complete. Start again.")).toBeInTheDocument();
  });
});
