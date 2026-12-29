import { screen, within } from "@testing-library/react";

import type { SubmissionSummary } from "@/lib/api/types";
import { mockApi, renderApp, submitter } from "@/test/render";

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

describe("DashboardPage", () => {
  it("tells a reviewer what is waiting for them, most urgent first", async () => {
    mockApi({ "GET /submissions": () => ({ submissions: rows }) });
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
    mockApi({ "GET /submissions": () => ({ submissions: rows.filter((item) => item.status === "approved") }) });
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
});
