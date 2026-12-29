import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import type { AuditChain, SecurityOverview, SsoConnection } from "@/lib/api/types";
import { httpError, mockApi, renderApp, reviewer } from "@/test/render";

import AuditLogPage from "./AuditLogPage";
import SecurityPage from "./SecurityPage";

const admin = { ...reviewer, id: "u-admin", role: "admin" as const };
const RETURN = "https://api.example.test/api/auth/sso/callback";

const chain: AuditChain = { intact: true, sealed_entries: 42, unsealed_entries: 0, problem: null, head_hash: "a".repeat(64), checked_at: "2026-03-02T05:00:00+00:00" };
const none: SsoConnection = { configured: false, redirect_uri: RETURN, roles: ["submitter", "compliance", "legal"] };
const connected: SsoConnection = {
  ...none, configured: true, issuer: "https://login.bank.example", client_id: "complyline", has_secret: true, secret_readable: true,
  domains: ["bank.example"], default_role: "submitter", enabled: true, required: false,
};

const overview = (sso: SsoConnection = none, change: Partial<SecurityOverview["settings"]> = {}, audit: AuditChain = chain): SecurityOverview => ({
  settings: {
    passwords: { minimum_length: 12, stored_as: "Argon2id hash" },
    sign_in: { session_length_hours: 12, lockout_after_failed_attempts: 5, lockout_window_minutes: 15 },
    organisation_separation: { enforced: true, mode: "database", detail: "Row-level security is on for 13 tables." },
    database: "PostgreSQL",
    environment: "production",
    ...change,
  },
  audit_chain: audit,
  sso,
});

const type = (label: string | RegExp, text: string) => fireEvent.change(screen.getByLabelText(label), { target: { value: text } });

describe("Sign-in and security", () => {
  it("says how people sign in and what protects the data", async () => {
    mockApi({ "GET /admin/security": () => overview() });
    renderApp(<SecurityPage />, { user: admin });
    expect(await screen.findByRole("heading", { name: "Everyone signs in with a password." })).toBeInTheDocument();
    expect(screen.getByText(RETURN)).toBeInTheDocument();
    expect(screen.getByText("At least 12 characters, stored as an Argon2id hash.")).toBeInTheDocument();
    expect(screen.getByText("5 wrong passwords lock an account for 15 minutes.")).toBeInTheDocument();
    expect(screen.getByText("Row-level security is on for 13 tables.")).toBeInTheDocument();
    expect(screen.getByText(/42 sealed entries, none changed or missing/)).toBeInTheDocument();
    // Nothing to remove yet, and nothing can be saved until the details are in.
    expect(screen.queryByRole("button", { name: "Remove" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });

  it("warns when the database is not keeping organisations apart, and when the log was altered", async () => {
    const broken: AuditChain = { ...chain, intact: false, problem: { seq: 7, kind: "changed", detail: "Entry 7 was changed after it was written." } };
    mockApi({
      "GET /admin/security": () =>
        overview(none, { organisation_separation: { enforced: false, mode: "application", detail: "This installation runs on a SQLite file, which has no row-level security." } }, broken),
    });
    renderApp(<SecurityPage />, { user: admin });
    expect(await screen.findByText("Organisations are kept apart by the application only")).toBeInTheDocument();
    expect(screen.getByText(/SQLite file, which has no row-level security/)).toBeInTheDocument();
    expect(screen.getByText("The audit log has been altered")).toBeInTheDocument();
    expect(screen.getByText("Entry 7 was changed after it was written.")).toBeInTheDocument();
  });

  it("saves a new connection with the domains split and the secret sent once", async () => {
    let saved: SsoConnection = none;
    const calls = mockApi({
      "GET /admin/security": () => overview(saved),
      "POST /admin/sso": () => (saved = connected),
    });
    renderApp(<SecurityPage />, { user: admin });
    await screen.findByRole("heading", { name: "Everyone signs in with a password." });
    type("Issuer address", " https://login.bank.example ");
    type("Client ID", "complyline");
    type("Client secret", "the-secret");
    type("Email domains", "Bank.example, @cards.bank.example");
    fireEvent.change(screen.getByLabelText("New people start as"), { target: { value: "compliance" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByText("Company sign-in saved")).toBeInTheDocument();
    expect(calls.find((call) => call.method === "POST")?.body).toEqual({
      issuer: "https://login.bank.example", client_id: "complyline", client_secret: "the-secret",
      domains: ["bank.example", "cards.bank.example"], default_role: "compliance", enabled: true, required: false,
    });
    expect(await screen.findByRole("heading", { name: /People at bank.example can sign in with their company account or with a password/ })).toBeInTheDocument();
    // The secret is not kept on the page, and is not needed again to change something else.
    expect(screen.getByLabelText("Client secret")).toHaveValue("");
    expect(screen.getByText(/Leave empty to keep it/)).toBeInTheDocument();
  });

  it("requires it only while it is on, and shows what the server refuses", async () => {
    const calls = mockApi({
      "GET /admin/security": () => overview(connected),
      "POST /admin/sso": () => {
        throw httpError(400, "bank.example is already connected by another organisation.");
      },
    });
    renderApp(<SecurityPage />, { user: admin });
    const require = await screen.findByRole("switch", { name: "Require it" });
    fireEvent.click(require);
    expect(require).toBeChecked();
    fireEvent.click(screen.getByRole("switch", { name: "Company sign-in is on" }));
    expect(require).not.toBeChecked();
    expect(require).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("bank.example is already connected by another organisation.")).toBeInTheDocument();
    expect(calls.find((call) => call.method === "POST")?.body).toMatchObject({ enabled: false, required: false, client_secret: "" });
  });

  it("tests the provider's address and shows the answer", async () => {
    const calls = mockApi({
      "GET /admin/security": () => overview(connected),
      "POST /admin/sso/test": () => ({ ok: false, detail: "The address answers for a different issuer than the one entered." }),
    });
    renderApp(<SecurityPage />, { user: admin });
    fireEvent.click(await screen.findByRole("button", { name: "Test the address" }));
    expect(await screen.findByText("The provider could not be checked")).toBeInTheDocument();
    expect(screen.getByText(/different issuer/)).toBeInTheDocument();
    expect(calls.find((call) => call.path === "/admin/sso/test")?.body).toEqual({ issuer: "https://login.bank.example" });
  });

  it("asks before removing the connection", async () => {
    let current: SsoConnection = { ...connected, required: true };
    const calls = mockApi({
      "GET /admin/security": () => overview(current),
      "DELETE /admin/sso": () => (current = none),
    });
    renderApp(<SecurityPage />, { user: admin });
    expect(await screen.findByRole("heading", { name: /must sign in with their company account/ })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Remove" }));
    const dialog = await screen.findByRole("alertdialog");
    expect(within(dialog).getByText(/no way in until an administrator sets a password/)).toBeInTheDocument();
    expect(calls.some((call) => call.method === "DELETE")).toBe(false);
    fireEvent.click(within(dialog).getByRole("button", { name: "Remove" }));
    expect(await screen.findByRole("heading", { name: "Everyone signs in with a password." })).toBeInTheDocument();
  });

  it("says when the saved secret has to be entered again", async () => {
    mockApi({ "GET /admin/security": () => overview({ ...connected, secret_readable: false }) });
    renderApp(<SecurityPage />, { user: admin });
    expect(await screen.findByText("Enter the client secret again")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });

  it("downloads the evidence pack for the chosen period", async () => {
    const saved: string[] = [];
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:pack", revokeObjectURL: () => {} }));
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      saved.push(this.download);
    });
    const calls = mockApi({ "GET /admin/security": () => overview(), "GET /admin/evidence-pack": () => ({}) });
    renderApp(<SecurityPage />, { user: admin });
    fireEvent.change(await screen.findByLabelText("Period"), { target: { value: "365" } });
    fireEvent.click(screen.getByRole("button", { name: "Download evidence pack" }));
    await waitFor(() => expect(saved).toHaveLength(1));
    expect(saved[0]).toMatch(/^complyline-evidence-\d{4}-\d{2}-\d{2}\.zip$/);
    expect(calls.some((call) => call.path === "/admin/evidence-pack")).toBe(true);
  });
});

describe("Audit log seal", () => {
  const entries = [{ id: "1", user_email: "rev@example.test", action: "login", entity_type: "", entity_id: "", detail: "", ip_address: "", timestamp: "2026-03-02T05:00:00+00:00" }];

  it("says the log was checked and is unchanged", async () => {
    mockApi({ "GET /audit-log": () => ({ entries }), "GET /audit-log/verify": () => chain });
    renderApp(<AuditLogPage />);
    expect(await screen.findByText(/all 42 sealed entries are in place and unchanged/)).toBeInTheDocument();
  });

  it("says so plainly when the log was altered", async () => {
    mockApi({
      "GET /audit-log": () => ({ entries }),
      "GET /audit-log/verify": () => ({ ...chain, intact: false, problem: { seq: 3, kind: "missing", detail: "Entry 3 is missing: the next one found is 4." } }),
    });
    renderApp(<AuditLogPage />);
    expect(await screen.findByText("The audit log has been altered")).toBeInTheDocument();
    expect(screen.getByText(/Entry 3 is missing/)).toBeInTheDocument();
    expect(screen.queryByText(/in place and unchanged/)).not.toBeInTheDocument();
  });
});
