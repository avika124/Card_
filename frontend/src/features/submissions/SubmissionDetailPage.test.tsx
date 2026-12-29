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

const TITLE = /Promotional APR without the go-to rate/;

describe("SubmissionDetailPage", () => {
  beforeEach(() => window.localStorage.clear());

  it("shows findings with the rule, the wording and the fix, and the overall risk", async () => {
    mockApi({ ...base, "GET /submissions/sub-1": () => detail() });
    open();
    const heading = await screen.findByRole("heading", { name: TITLE });
    // The first finding is opened out; the document shows its number.
    const item = heading.closest("li")!;
    expect(within(heading).getByRole("button")).toHaveAttribute("aria-expanded", "true");
    expect(within(item).getByText("Why it matters")).toBeInTheDocument();
    expect(within(item).getByText("12 CFR 1026.16")).toBeInTheDocument();
    expect(within(item).getByText("How to fix it")).toBeInTheDocument();
    expect(within(item).getByText("State the go-to rate.")).toBeInTheDocument();
    expect(screen.getByText("High risk")).toBeInTheDocument();
    expect(screen.getByText(/1 high finding is open/)).toBeInTheDocument();
    // A passed check is listed apart from the issues, not among them.
    expect(within(screen.getByRole("list", { name: "Open findings" })).getAllByRole("listitem")).toHaveLength(1);
    expect(screen.queryByText("Opt-out notice present")).not.toBeInTheDocument();
    const passed = screen.getByRole("tab", { name: /Passed/ });
    expect(passed).toHaveTextContent("1");
    fireEvent.mouseDown(passed);
    expect(await screen.findByText("Opt-out notice present")).toBeInTheDocument();
  });

  it("marks the quoted wording in the document, and links it with its finding both ways", async () => {
    mockApi({
      ...base,
      "GET /submissions/sub-1": () =>
        detail({ findings: [finding("f1", "high", "Promotional APR without the go-to rate"), finding("f3", "medium", "Vague call to action", { excerpt: "Tap to activate" })] }),
    });
    open();
    // Found despite the line break and the different capitals. The first finding starts opened out.
    const first = await screen.findByRole("button", { name: /Go to the finding: Promotional APR without the go-to rate/ });
    expect(first).toHaveTextContent("0% intro APR for 15 months");
    expect(first).toHaveAttribute("aria-pressed", "true");
    const second = screen.getByRole("button", { name: /Go to the finding: Vague call to action/ });
    expect(second).toHaveAttribute("aria-pressed", "false");

    // From the document to the finding: it opens out and takes the keyboard.
    fireEvent.click(second);
    const heading = screen.getByRole("heading", { name: /Vague call to action/ });
    await waitFor(() => expect(within(heading).getByRole("button")).toHaveFocus());
    expect(within(heading).getByRole("button")).toHaveAttribute("aria-expanded", "true");
    expect(within(screen.getByRole("heading", { name: TITLE })).getByRole("button")).toHaveAttribute("aria-expanded", "false");
    expect(second).toHaveAttribute("aria-pressed", "true");

    // And back from the finding to its wording.
    fireEvent.click(screen.getByRole("button", { name: "Show in the document" }));
    await waitFor(() => expect(second).toHaveFocus());
  });

  it("moves between findings with J and K, unless the shortcuts are switched off", async () => {
    mockApi({
      ...base,
      "GET /submissions/sub-1": () =>
        detail({ findings: [finding("f1", "high", "Promotional APR without the go-to rate"), finding("f3", "medium", "Vague call to action", { excerpt: "Tap to activate" })] }),
    });
    open();
    const first = () => within(screen.getByRole("heading", { name: TITLE })).getByRole("button");
    const second = () => within(screen.getByRole("heading", { name: /Vague call to action/ })).getByRole("button");
    await screen.findByRole("heading", { name: TITLE });
    fireEvent.keyDown(window, { key: "j" });
    expect(second()).toHaveAttribute("aria-expanded", "true");
    fireEvent.keyDown(window, { key: "k" });
    expect(first()).toHaveAttribute("aria-expanded", "true");

    fireEvent.click(screen.getByRole("button", { name: "Keyboard shortcuts on" }));
    fireEvent.keyDown(window, { key: "j" });
    expect(first()).toHaveAttribute("aria-expanded", "true");
    fireEvent.keyDown(window, { key: "r" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("does not offer to show wording that is not in the document", async () => {
    mockApi({ ...base, "GET /submissions/sub-1": () => detail({ findings: [finding("f1", "high", "Missing disclosure", { excerpt: "annual fee of $95" })] }) });
    open();
    expect(await screen.findByRole("heading", { name: /Missing disclosure/ })).toBeInTheDocument();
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

  it("shows suggested wording as a redline: the old wording struck through, the new written in", async () => {
    const writeText = vi.fn(async () => {});
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
    const wording = "0% intro APR for 15 months, then [standard purchase APR]";
    mockApi({
      ...base,
      "GET /submissions/sub-1": () => detail({ findings: [finding("f1", "high", "Promotional APR without the go-to rate", { suggested_wording: wording })] }),
    });
    const { container } = open();
    const item = (await screen.findByRole("heading", { name: TITLE })).closest("li")!;
    expect(within(item).getByText("Suggested wording")).toBeInTheDocument();
    expect(within(item).getByText(/A draft from the analysis/)).toBeInTheDocument();
    fireEvent.click(within(item).getByRole("button", { name: "Copy wording" }));
    expect(writeText).toHaveBeenCalledWith(wording);

    // As submitted, nothing is struck through.
    expect(container.querySelector("del")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Changes" }));
    expect(container.querySelector("del")).toHaveTextContent("0% intro APR for 15 months");
    expect(container.querySelector("ins")).toHaveTextContent(wording);
    expect(screen.getByText(/1 of 1 marked passage struck through/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Copy the revised text" }));
    expect(writeText).toHaveBeenLastCalledWith(`Boost your cash back. ${wording} on purchases. Tap to activate.`);
  });

  it("says so in the Changes view when the analysis offered no wording", async () => {
    mockApi({ ...base, "GET /submissions/sub-1": () => detail() });
    const { container } = open();
    await screen.findByRole("heading", { name: TITLE });
    fireEvent.click(screen.getByRole("button", { name: "Changes" }));
    expect(screen.getByText(/The analysis offered no replacement wording/)).toBeInTheDocument();
    expect(container.querySelector("del")).toBeNull();
    expect(screen.queryByRole("button", { name: "Copy the revised text" })).not.toBeInTheDocument();
  });

  it("while the analysis runs, says so and shows no findings or decision", async () => {
    mockApi({
      ...base,
      "GET /submissions/sub-1": () => detail({ status: "analyzing", findings: [] }),
      "GET /submissions/sub-1/status": () => ({ id: "sub-1", status: "analyzing", done: false }),
    });
    open();
    expect(await screen.findByText("Analysing the document")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Download report" })).not.toBeInTheDocument();
  });

  it("a failed analysis is shown as a failure, never as a clean result", async () => {
    mockApi({ ...base, "GET /submissions/sub-1": () => detail({ status: "failed", findings: [], analysis_error: "The AI service returned an error (529)." }) });
    open();
    expect(await screen.findByText("The analysis could not be completed")).toBeInTheDocument();
    expect(screen.getByText("The AI service returned an error (529).")).toBeInTheDocument();
    expect(screen.queryByText("No issues")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
  });

  it("a reviewer cannot reject without saying why", async () => {
    const calls = mockApi({ ...base, "GET /submissions/sub-1": () => detail(), "POST /submissions/sub-1/review": () => ({ ok: true }) });
    open();
    fireEvent.click(await screen.findByRole("button", { name: "Reject" }));
    const dialog = await screen.findByRole("dialog", { name: "Reject this document" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Record decision" }));
    expect(await screen.findByText("Explain why, so the submitter knows what to change.")).toBeInTheDocument();
    expect(calls.some((call) => call.method === "POST")).toBe(false);

    fireEvent.change(within(dialog).getByLabelText(/Notes for the submitter/), { target: { value: " Add the go-to rate. " } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Record decision" }));
    expect(await screen.findByText("Document rejected")).toBeInTheDocument();
    expect(calls.find((call) => call.method === "POST")!.body).toEqual({ decision: "rejected", notes: "Add the go-to rate." });
  });

  it("puts the open findings into the note on request", async () => {
    mockApi({ ...base, "GET /submissions/sub-1": () => detail() });
    open();
    fireEvent.click(await screen.findByRole("button", { name: "Reject" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Add the 1 open finding to the notes" }));
    expect(within(dialog).getByLabelText(/Notes for the submitter/)).toHaveValue("1. Promotional APR without the go-to rate (12 CFR 1026.16). State the go-to rate.");
  });

  it("approving over an open high-severity finding is called out, and a key asks for the same confirmation", async () => {
    const calls = mockApi({ ...base, "GET /submissions/sub-1": () => detail(), "POST /submissions/sub-1/review": () => ({ ok: true }) });
    open();
    await screen.findByRole("heading", { name: TITLE });
    fireEvent.keyDown(window, { key: "a" });
    const dialog = await screen.findByRole("dialog", { name: "Approve this document" });
    expect(within(dialog).getByText("1 high-severity finding is still open")).toBeInTheDocument();
    // The key only opens the confirmation; nothing is recorded until it is confirmed.
    expect(calls.some((call) => call.method === "POST")).toBe(false);
  });

  it("a submitter sees the result but cannot decide or set findings aside", async () => {
    mockApi({
      ...base,
      "GET /submissions/sub-1": () =>
        detail({ status: "rejected", reviews: [{ id: "r1", decision: "rejected", notes: "Add the go-to rate.", reviewer_name: "Riley Reviewer", reviewed_at: "2026-06-01T10:00:00+00:00" }] }),
    });
    open({ user: submitter });
    expect(await screen.findByRole("heading", { name: TITLE })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Not an issue" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Change the decision" })).not.toBeInTheDocument();
    expect(screen.getByText("Add the go-to rate.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Check pricing/ })).not.toBeInTheDocument();
    // A key does not open a decision for someone who cannot make one.
    fireEvent.keyDown(window, { key: "a" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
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
