import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import type { Finding, Submission, SubmissionDetail } from "@/lib/api/types";
import { httpError, mockApi, renderApp, submitter } from "@/test/render";

import SubmissionDetailPage from "./SubmissionDetailPage";

const submission: Submission = {
  id: "sub-1",
  title: "Spring mailer",
  document_name: "",
  document_text: "Boost your cash back. 0% intro APR\nfor 15 months on purchases. Tap to activate.",
  doc_type: "marketing",
  product: "Freedom Unlimited",
  channel: "email",
  submitted_by: "u-submitter",
  submitter_name: "Sam Submitter",
  submitter_email: "sub@example.test",
  status: "pending",
  priority: "normal",
  regulations: ["udaap", "tila"],
  run_conflict: false,
  submitted_at: new Date().toISOString(),
  reviewed_at: null,
  analysis_error: "",
};

const finding = (id: string, severity: Finding["severity"], issue: string, extra: Partial<Finding> = {}): Finding => ({
  id,
  severity,
  issue,
  regulation: "udaap",
  detail: "Detail of the issue.",
  regulatory_citation: "12 CFR 1026.16",
  excerpt: "0% Intro APR for 15 months",
  recommendation: "State the go-to rate.",
  is_false_positive: false,
  ...extra,
});

const base = {
  "GET /regulations": () => ({ regulations: { udaap: { label: "UDAAP", description: "" }, tila: { label: "TILA", description: "" } } }),
  "GET /memory/doc-types": () => ({ doc_types: { marketing: "Marketing Materials" } }),
};

const detail = (over: Partial<SubmissionDetail> & { status?: Submission["status"]; analysis_error?: string } = {}): SubmissionDetail => ({
  submission: { ...submission, status: over.status ?? submission.status, analysis_error: over.analysis_error ?? "" },
  findings: over.findings ?? [finding("f1", "high", "Promotional APR without the go-to rate"), finding("f2", "pass", "Opt-out notice present")],
  conflicts: over.conflicts ?? [],
  reviews: over.reviews ?? [],
});

const open = (options: Parameters<typeof renderApp>[1] = {}) =>
  renderApp(<SubmissionDetailPage />, { at: "/submissions/sub-1", path: "/submissions/:id", ...options });

describe("SubmissionDetailPage", () => {
  it("shows findings with the rule, the wording and the fix, and the overall risk", async () => {
    mockApi({ ...base, "GET /submissions/sub-1": () => detail() });
    open();
    expect(await screen.findByRole("heading", { name: "Promotional APR without the go-to rate" })).toBeInTheDocument();
    const finding = screen.getByRole("heading", { name: "Promotional APR without the go-to rate" }).closest("li")!;
    expect(within(finding).getByText("Why it matters")).toBeInTheDocument();
    expect(within(finding).getByText("Rule: 12 CFR 1026.16")).toBeInTheDocument();
    expect(within(finding).getByText("How to fix it")).toBeInTheDocument();
    expect(within(finding).getByText("State the go-to rate.")).toBeInTheDocument();
    expect(screen.getByText("High risk")).toBeInTheDocument();
    expect(screen.getByText(/1 high finding is open/)).toBeInTheDocument();
    // A passed check is listed apart from the issues, not among them.
    expect(within(screen.getByRole("list", { name: "Open findings" })).getAllByRole("listitem")).toHaveLength(1);
    expect(screen.getByText("1 check passed")).toBeInTheDocument();
  });

  it("highlights the quoted wording in the document, and links it with its finding both ways", async () => {
    mockApi({ ...base, "GET /submissions/sub-1": () => detail() });
    open();
    // Found despite the line break and the different capitals.
    const passage = await screen.findByRole("button", { name: /Go to the finding: Promotional APR without the go-to rate/ });
    expect(passage).toHaveTextContent("0% intro APR for 15 months");
    expect(passage).toHaveAttribute("aria-pressed", "false");

    fireEvent.click(screen.getByRole("button", { name: "Show in the document" }));
    expect(passage).toHaveAttribute("aria-pressed", "true");
    await waitFor(() => expect(passage).toHaveFocus());

    fireEvent.click(passage);
    await waitFor(() => expect(screen.getByRole("heading", { name: "Promotional APR without the go-to rate" })).toHaveFocus());
  });

  it("does not offer to show wording that is not in the document", async () => {
    mockApi({ ...base, "GET /submissions/sub-1": () => detail({ findings: [finding("f1", "high", "Missing disclosure", { excerpt: "annual fee of $95" })] }) });
    open();
    expect(await screen.findByRole("heading", { name: "Missing disclosure" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Show in the document" })).not.toBeInTheDocument();
    expect(screen.getByText("Nothing is highlighted.")).toBeInTheDocument();
  });

  it("copies the suggested fix", async () => {
    const writeText = vi.fn(async () => {});
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
    mockApi({ ...base, "GET /submissions/sub-1": () => detail() });
    open();
    fireEvent.click(await screen.findByRole("button", { name: "Copy the fix" }));
    expect(writeText).toHaveBeenCalledWith("State the go-to rate.");
    expect(await screen.findByText("Copied")).toBeInTheDocument();
  });

  it("while the analysis runs, says so and shows no findings or decision", async () => {
    mockApi({
      ...base,
      "GET /submissions/sub-1": () => detail({ status: "analyzing", findings: [] }),
      "GET /submissions/sub-1/status": () => ({ id: "sub-1", status: "analyzing", done: false }),
    });
    open();
    expect(await screen.findByText("Analysing the document")).toBeInTheDocument();
    expect(screen.queryByText("Your decision")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Download report" })).not.toBeInTheDocument();
  });

  it("a failed analysis is shown as a failure, never as a clean result", async () => {
    mockApi({ ...base, "GET /submissions/sub-1": () => detail({ status: "failed", findings: [], analysis_error: "The AI service returned an error (529)." }) });
    open();
    expect(await screen.findByText("The analysis could not be completed")).toBeInTheDocument();
    expect(screen.getByText("The AI service returned an error (529).")).toBeInTheDocument();
    expect(screen.queryByText("No issues")).not.toBeInTheDocument();
    expect(screen.queryByText("Your decision")).not.toBeInTheDocument();
  });

  it("a reviewer cannot reject without saying why", async () => {
    const calls = mockApi({ ...base, "GET /submissions/sub-1": () => detail(), "POST /submissions/sub-1/review": () => ({ ok: true }) });
    open();
    fireEvent.click(await screen.findByRole("radio", { name: /Reject/ }));
    fireEvent.click(screen.getByRole("button", { name: "Record decision" }));
    expect(await screen.findByText("Explain why, so the submitter knows what to change.")).toBeInTheDocument();
    expect(calls.some((call) => call.method === "POST")).toBe(false);

    fireEvent.change(screen.getByLabelText(/Notes for the submitter/), { target: { value: " Add the go-to rate. " } });
    fireEvent.click(screen.getByRole("button", { name: "Record decision" }));
    expect(await screen.findByText("Document rejected")).toBeInTheDocument();
    expect(calls.find((call) => call.method === "POST")!.body).toEqual({ decision: "rejected", notes: "Add the go-to rate." });
  });

  it("approving over an open high-severity finding is called out", async () => {
    mockApi({ ...base, "GET /submissions/sub-1": () => detail() });
    open();
    fireEvent.click(await screen.findByRole("radio", { name: /Approve/ }));
    expect(screen.getByText("1 high-severity finding is still open")).toBeInTheDocument();
  });

  it("a submitter sees the result but cannot decide or set findings aside", async () => {
    mockApi({
      ...base,
      "GET /submissions/sub-1": () =>
        detail({ status: "rejected", reviews: [{ id: "r1", decision: "rejected", notes: "Add the go-to rate.", reviewer_name: "Riley Reviewer", reviewed_at: "2026-06-01T10:00:00+00:00" }] }),
    });
    open({ user: submitter });
    expect(await screen.findByRole("heading", { name: "Promotional APR without the go-to rate" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Not an issue" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Record decision" })).not.toBeInTheDocument();
    expect(screen.getByText("Add the go-to rate.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Check pricing/ })).not.toBeInTheDocument();
  });

  it("setting a finding aside asks first, then tells the server", async () => {
    const calls = mockApi({ ...base, "GET /submissions/sub-1": () => detail(), "POST /findings/f1/false-positive": () => ({ ok: true }) });
    open();
    fireEvent.click(await screen.findByRole("button", { name: "Not an issue" }));
    const dialog = await screen.findByRole("alertdialog");
    expect(calls.some((call) => call.method === "POST")).toBe(false);
    fireEvent.click(within(dialog).getByRole("button", { name: "Set aside" }));
    expect(await screen.findByText("Finding set aside")).toBeInTheDocument();
    expect(calls.some((call) => call.method === "POST" && call.path === "/findings/f1/false-positive")).toBe(true);
  });

  it("says so when the submission does not exist or is not theirs", async () => {
    mockApi({
      ...base,
      "GET /submissions/sub-1": () => {
        throw httpError(404, "Submission not found.");
      },
    });
    open();
    expect(await screen.findByText("Submission not found")).toBeInTheDocument();
  });
});
