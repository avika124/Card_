import { fireEvent, screen, within } from "@testing-library/react";

import type { SubmissionSummary } from "@/lib/api/types";
import { mockApi, renderApp } from "@/test/render";

import QueuePage from "./QueuePage";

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
  row("b", "Branch flyer", { status: "in_review", priority: "urgent", submitter_name: "Pat Planner" }),
  row("c", "Landing page", { status: "approved" }),
];

describe("QueuePage", () => {
  it("lists what is waiting, most urgent first, each a link to its review screen", async () => {
    mockApi({ "GET /submissions": () => ({ submissions: rows }) });
    renderApp(<QueuePage />, { at: "/queue", path: "/queue" });
    const queue = within(await screen.findByRole("navigation", { name: "Documents waiting for review" }));
    const links = await queue.findAllByRole("link");
    expect(links.map((link) => link.getAttribute("href"))).toEqual(["/queue/b", "/queue/a"]);
    expect(links[0]).toHaveTextContent("Urgent");
    expect(links[0]).toHaveTextContent("In review");
    expect(links[1]).toHaveTextContent("High risk: 2 high, 1 medium");
    expect(screen.getByText("2 documents waiting")).toBeInTheDocument();
    // Decided documents are not in the queue.
    expect(queue.queryByText("Landing page")).not.toBeInTheDocument();
  });

  it("narrows the queue by title, product or person", async () => {
    mockApi({ "GET /submissions": () => ({ submissions: rows }) });
    renderApp(<QueuePage />, { at: "/queue", path: "/queue" });
    await screen.findByText("Spring mailer");
    fireEvent.change(screen.getByRole("searchbox", { name: "Search the queue" }), { target: { value: "planner" } });
    expect(screen.queryByText("Spring mailer")).not.toBeInTheDocument();
    expect(screen.getByText("Branch flyer")).toBeInTheDocument();
    fireEvent.change(screen.getByRole("searchbox", { name: "Search the queue" }), { target: { value: "zzz" } });
    expect(screen.getByText("Nothing matches that search")).toBeInTheDocument();
  });

  it("opens the chosen document beside the queue and marks its row", async () => {
    mockApi({
      "GET /submissions": () => ({ submissions: rows }),
      "GET /regulations": () => ({ regulations: { udaap: { label: "UDAAP", description: "" } } }),
      "GET /memory/doc-types": () => ({ doc_types: { marketing: "Marketing Materials" } }),
      "GET /submissions/a": () => ({ submission: { ...rows[0], document_text: "Enjoy 0% intro APR." }, findings: [], conflicts: [], reviews: [] }),
    });
    renderApp(<QueuePage />, { at: "/queue/a", path: "/queue/:id" });
    expect(await screen.findByRole("heading", { level: 1, name: "Spring mailer" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Spring mailer/ })).toHaveAttribute("aria-current", "true");
    expect(screen.getByRole("link", { name: /Branch flyer/ })).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("button", { name: "Approve" })).toBeInTheDocument();
  });
});
