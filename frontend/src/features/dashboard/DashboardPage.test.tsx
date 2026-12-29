import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import type { SubmissionSummary } from "@/lib/api/types";
import { mockApi, renderApp, reviewer, submitter } from "@/test/render";

import DashboardPage from "./DashboardPage";

function row(id: string, title: string, over: Partial<SubmissionSummary> = {}): SubmissionSummary {
  return {
    id,
    title,
    document_name: "",
    doc_type: "marketing",
    product: "Freedom Unlimited",
    channel: "email",
    submitted_by: "u-submitter",
    submitter_name: "Sam Submitter",
    submitter_email: "sub@example.test",
    status: "pending",
    priority: "normal",
    regulations: ["udaap"],
    run_conflict: false,
    submitted_at: "2026-03-01T09:00:00+00:00",
    reviewed_at: null,
    analysis_error: "",
    finding_counts: { high: 0, medium: 0, low: 0, pass: 0 },
    conflict_count: 0,
    overall_risk: "pass",
    ...over,
  };
}

const rows = [
  row("a", "Spring mailer", { overall_risk: "high", finding_counts: { high: 2, medium: 1, low: 0, pass: 0 } }),
  row("b", "Branch flyer", { status: "in_review", priority: "urgent", overall_risk: "medium", finding_counts: { high: 0, medium: 1, low: 0, pass: 0 } }),
  row("c", "Landing page", { status: "approved", reviewed_at: "2026-03-02T09:00:00+00:00" }),
  row("d", "Call script", { status: "rejected", reviewed_at: "2026-03-03T09:00:00+00:00" }),
  row("e", "Agreement update", { status: "failed", overall_risk: null }),
];

/** A set-up organisation: the library and company memory hold something. */
const ready = {
  "GET /kb/stats": () => ({ regulations: 3, policies: 0, agreements: 0, total_chunks: 40 }),
  "GET /memory/stats": () => ({ total: 12 }),
};
const admin = { ...reviewer, id: "u-admin", role: "admin" as const };
const person = (id: string, active = true) => ({ ...reviewer, id, is_active: active });

describe("DashboardPage", () => {
  it("tells a reviewer what is waiting for them, most urgent first", async () => {
    mockApi({ ...ready, "GET /submissions": () => ({ submissions: rows }) });
    renderApp(<DashboardPage />);
    expect(await screen.findByRole("heading", { level: 1, name: "2 documents need your decision" })).toBeInTheDocument();
    expect(screen.getByText(/1 is high risk\./)).toBeInTheDocument();

    const waiting = within(screen.getByRole("list", { name: "Documents waiting for your decision" })).getAllByRole("link");
    expect(waiting).toHaveLength(2);
    expect(waiting[0]).toHaveTextContent("Branch flyer"); // urgent comes before normal
    expect(waiting[0]).toHaveTextContent("Urgent");
    expect(waiting[1]).toHaveTextContent("Spring mailer");
    expect(waiting[1]).toHaveTextContent("High risk");
    expect(waiting[1]).toHaveTextContent("2 high, 1 medium");
    expect(waiting[1]).toHaveAttribute("href", "/submissions/a");

    const decided = within(screen.getByRole("list", { name: "Recently decided documents" })).getAllByRole("link");
    expect(decided.map((item) => item.textContent)).toEqual([expect.stringContaining("Call script"), expect.stringContaining("Landing page")]);
    // A failed analysis is not something a reviewer can decide.
    expect(screen.queryByText("Agreement update")).not.toBeInTheDocument();
  });

  it("tells a reviewer when nothing is waiting", async () => {
    mockApi({ ...ready, "GET /submissions": () => ({ submissions: rows.filter((item) => item.status === "approved") }) });
    renderApp(<DashboardPage />);
    expect(await screen.findByRole("heading", { level: 1, name: "Nothing is waiting for you" })).toBeInTheDocument();
  });

  it("shows a submitter what needs their attention before what is still with the reviewers", async () => {
    mockApi({ "GET /submissions": () => ({ submissions: rows }) });
    renderApp(<DashboardPage />, { user: submitter });
    expect(await screen.findByRole("heading", { level: 1, name: "2 documents need your attention" })).toBeInTheDocument();
    const attention = screen.getByRole("list", { name: "Documents that need your attention" });
    expect(within(attention).getByRole("link", { name: /Call script/ })).toHaveTextContent("Rejected");
    expect(within(attention).getByRole("link", { name: /Agreement update/ })).toHaveTextContent("The analysis did not finish");
    expect(within(screen.getByRole("list", { name: "Documents with the reviewers" })).getAllByRole("link")).toHaveLength(2);
    expect(within(screen.getByRole("list", { name: "Approved documents" })).getAllByRole("link")).toHaveLength(1);
  });

  it("invites a submitter with nothing submitted to send a first document", async () => {
    mockApi({ "GET /submissions": () => ({ submissions: [] }) });
    renderApp(<DashboardPage />, { user: submitter });
    expect(await screen.findByRole("heading", { level: 1, name: "Nothing submitted yet" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Submit a document" })).toHaveAttribute("href", "/submit");
  });

  describe("first-time checklist", () => {
    beforeEach(() => window.localStorage.clear());
    const empty = {
      "GET /submissions": () => ({ submissions: [] }),
      "GET /kb/stats": () => ({ regulations: 0, policies: 0, agreements: 0, total_chunks: 0 }),
      "GET /memory/stats": () => ({ total: 0 }),
    };

    it("lists what a new organisation still has to do, with a link for each step", async () => {
      mockApi({ ...empty, "GET /auth/users": () => ({ users: [person("u-admin")] }) });
      renderApp(<DashboardPage />, { user: admin });
      const list = within(await screen.findByRole("region", { name: "Get set up" }));
      expect(list.getAllByRole("listitem")).toHaveLength(4);
      expect(list.getByRole("link", { name: "Open Regulations" })).toHaveAttribute("href", "/library/regulations");
      expect(list.getByRole("link", { name: "Open Company memory" })).toHaveAttribute("href", "/library/company-memory");
      expect(list.getByRole("link", { name: "Open People" })).toHaveAttribute("href", "/settings/people");
      expect(list.getByRole("link", { name: "Submit a document" })).toHaveAttribute("href", "/submit");
    });

    it("ticks a step from the real state of the system", async () => {
      mockApi({
        ...empty,
        "GET /kb/stats": () => ({ regulations: 2, policies: 0, agreements: 0, total_chunks: 30 }),
        "GET /auth/users": () => ({ users: [person("u-admin"), person("u-2"), person("u-3", false)] }),
      });
      renderApp(<DashboardPage />, { user: admin });
      const list = within(await screen.findByRole("region", { name: "Get set up" }));
      const items = list.getAllByRole("listitem");
      expect(items[0]).toHaveTextContent("Load the regulations");
      expect(items[0]).toHaveTextContent("Done");
      expect(items[1]).not.toHaveTextContent("Done");
      expect(items[2]).toHaveTextContent("Done"); // a second active person exists
    });

    it("does not ask a reviewer who is not an administrator to add people", async () => {
      const calls = mockApi(empty);
      renderApp(<DashboardPage />);
      const list = within(await screen.findByRole("region", { name: "Get set up" }));
      expect(list.getAllByRole("listitem")).toHaveLength(3);
      expect(calls.some((call) => call.path === "/auth/users")).toBe(false);
    });

    it("goes away once everything is done", async () => {
      mockApi({ ...ready, "GET /submissions": () => ({ submissions: rows }) });
      renderApp(<DashboardPage />);
      expect(await screen.findByRole("heading", { level: 1 })).toBeInTheDocument();
      await waitFor(() => expect(screen.queryByRole("progressbar")).not.toBeInTheDocument());
      expect(screen.queryByRole("region", { name: "Get set up" })).not.toBeInTheDocument();
    });

    it("can be hidden, and stays hidden", async () => {
      mockApi(empty);
      const first = renderApp(<DashboardPage />);
      fireEvent.click(await screen.findByRole("button", { name: "Hide this list" }));
      expect(screen.queryByRole("region", { name: "Get set up" })).not.toBeInTheDocument();
      first.unmount();

      renderApp(<DashboardPage />);
      expect(await screen.findByRole("heading", { level: 1, name: "Nothing is waiting for you" })).toBeInTheDocument();
      expect(screen.queryByRole("region", { name: "Get set up" })).not.toBeInTheDocument();
    });

    it("is not shown to someone who only submits", async () => {
      const calls = mockApi({ "GET /submissions": () => ({ submissions: [] }) });
      renderApp(<DashboardPage />, { user: submitter });
      expect(await screen.findByRole("heading", { level: 1, name: "Nothing submitted yet" })).toBeInTheDocument();
      expect(calls.map((call) => call.path)).toEqual(["/submissions"]);
    });
  });
});
