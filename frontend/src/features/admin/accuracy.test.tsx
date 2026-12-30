import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import type { AccuracyOverview, AccuracyResult, AccuracyRun } from "@/lib/api/types";
import { httpError, mockApi, renderApp, reviewer } from "@/test/render";

import AccuracyPage from "./AccuracyPage";

const finding = { regulation: "UDAAP", severity: "high" as const, issue: "Fee claim contradicted", regulatory_citation: "12 U.S.C. 5531", excerpt: "No fees of any kind, ever" };

const results: AccuracyResult[] = [
  {
    key: "promo-email", title: "Marketing email: introductory rate", control: false, status: "done",
    problems: [
      { key: "no-fees", what: "\"No fees\" is contradicted by the fees listed.", citation: "12 U.S.C. 5531, 5536", regulation: "UDAAP", caught: true, how: "quoted", severity: "high", filed_as_expected: true, finding },
      { key: "promo", what: "A 0% rate is advertised without the rate that follows.", citation: "12 CFR 1026.16(g)(4)", regulation: "TILA / Reg Z / CARD Act", caught: false },
    ],
    false_alarms: [], minor_notes: [],
    not_judged: [{ ...finding, severity: "low", issue: "Two minutes claim", excerpt: "Apply in two minutes" }],
  },
  {
    key: "control-promo", title: "Control: advertisement with its terms", control: true, status: "done", problems: [],
    false_alarms: [{ ...finding, severity: "medium", issue: "Rate range too wide", excerpt: "19.24% to 27.24%" }], minor_notes: [], not_judged: [],
  },
];

const latest: AccuracyRun = {
  id: "run-1", status: "done", set_version: "2026.1", model: "claude-test", library_loaded: true, started_at: "2026-03-02T15:00:00+00:00",
  finished_at: "2026-03-02T15:06:00+00:00", started_by_name: "Dana Reviewer", error: "", documents_done: 2, results,
  summary: { documents: 2, documents_done: 2, documents_failed: 0, planted: 2, caught: 1, caught_as_serious: 1, caught_under_expected_regulation: 1, missed: 1, controls: 1, controls_clean: 0, false_alarms: 1, not_judged: 1 },
};

const overview = (change: Partial<AccuracyOverview> = {}): AccuracyOverview => ({
  set: {
    version: "2026.1", documents: 2, planted: 2, controls: 1,
    cases: [
      { key: "promo-email", title: "Marketing email: introductory rate", control: false, text: "Enjoy a 0% intro APR. No fees of any kind, ever.",
        planted: [{ key: "no-fees", what: "\"No fees\" is contradicted by the fees listed.", citation: "12 U.S.C. 5531, 5536", regulation: "UDAAP" }] },
      { key: "control-promo", title: "Control: advertisement with its terms", control: true, text: "0% for 12 months, then 19.24% to 27.24%.", planted: [] },
    ],
  },
  limits: "This measures the documents listed here. The expected answers were written with the product, not by your counsel.",
  model: "claude-test", library_loaded: true, running: null, latest: null, history: [],
  ...change,
});

describe("Accuracy check", () => {
  it("before a first run, says what it will do and asks before using the AI", async () => {
    const calls: string[] = [];
    let started = false;
    mockApi({
      "GET /accuracy": () => overview(started ? { running: { ...latest, status: "running", summary: null, finished_at: null, documents_done: 0 } } : {}),
      "POST /accuracy/runs": () => { calls.push("start"); started = true; return { id: "run-1" }; },
    });
    renderApp(<AccuracyPage />, { user: reviewer });
    expect(await screen.findByText("The check has not been run yet")).toBeInTheDocument();
    expect(screen.getByText(/not by your counsel/)).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole("button", { name: "Run the check" })[0]!);
    const dialog = await screen.findByRole("alertdialog", { name: "Run the accuracy check?" });
    expect(within(dialog).getByText(/about the same use as 2 submissions/)).toBeInTheDocument();
    expect(calls).toEqual([]);                                   // nothing is spent until it is confirmed
    fireEvent.click(within(dialog).getByRole("button", { name: "Run the check" }));

    await waitFor(() => expect(calls).toEqual(["start"]));
    expect(await screen.findByText("The check is running")).toBeInTheDocument();
    expect(screen.getByText(/0 of 2 documents analysed/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run the check" })).toBeDisabled();
  });

  it("shows what was found, what was missed and what was raised wrongly", async () => {
    mockApi({ "GET /accuracy": () => overview({ latest, history: [latest, { ...latest, id: "run-0", started_at: "2026-02-01T15:00:00+00:00" }] }) });
    renderApp(<AccuracyPage />, { user: reviewer });
    expect(await screen.findByRole("heading", { name: "1 of 2 planted problems were found, and 1 false alarm was raised on 1 clean documents." })).toBeInTheDocument();
    expect(screen.getByText(/by Dana Reviewer/)).toHaveTextContent("model claude-test · regulation library loaded · test set 2026.1");

    const table = screen.getByRole("table", { name: "Each planted problem and whether the analysis found it" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows[0]).toHaveTextContent("Missed");                  // misses come first
    expect(rows[0]).toHaveTextContent("A 0% rate is advertised without the rate that follows.");
    expect(rows[1]).toHaveTextContent("Found");
    expect(rows[1]).toHaveTextContent("The analysis said: Fee claim contradicted");

    expect(screen.getByText("Rate range too wide")).toBeInTheDocument();     // the false alarm
    expect(screen.getByText("Two minutes claim")).toBeInTheDocument();       // raised, not judged
    expect(screen.getByRole("table", { name: "Earlier runs of the accuracy check" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run the check again" })).toBeEnabled();
  });

  it("warns when the regulation library is empty, when documents failed, and when the last run did not finish", async () => {
    const failedDoc: AccuracyResult = { key: "x", title: "SCRA letter", control: false, status: "error", error: "The AI service is busy.", problems: [], false_alarms: [], minor_notes: [], not_judged: [] };
    mockApi({ "GET /accuracy": () => overview({ library_loaded: false, latest: { ...latest, results: [...results, failedDoc], set_version: "2025.9" } }) });
    const first = renderApp(<AccuracyPage />, { user: reviewer });
    expect(await screen.findByText("The regulation library is empty")).toBeInTheDocument();
    expect(screen.getByText("1 document could not be analysed")).toBeInTheDocument();
    expect(screen.getByText("The test documents have changed since this run")).toBeInTheDocument();
    first.unmount();

    mockApi({ "GET /accuracy": () => overview({ history: [{ ...latest, status: "failed", summary: null, error: "None of the documents could be analysed." }] }) });
    renderApp(<AccuracyPage />, { user: reviewer });
    expect(await screen.findByText("The last check did not finish")).toBeInTheDocument();
    expect(screen.getByText(/None of the documents could be analysed\./)).toBeInTheDocument();
  });

  it("lets a reader open each test document and its answers", async () => {
    mockApi({ "GET /accuracy": () => overview() });
    renderApp(<AccuracyPage />, { user: reviewer });
    const summary = await screen.findByText("Marketing email: introductory rate");
    fireEvent.click(summary);
    expect(screen.getByText("Enjoy a 0% intro APR. No fees of any kind, ever.")).toBeInTheDocument();
    expect(screen.getByText("Written to contain no problems. A high or medium finding here counts as a false alarm.")).toBeInTheDocument();
  });

  it("says so when the page cannot be loaded", async () => {
    mockApi({ "GET /accuracy": () => { throw httpError(503, "The service is temporarily unavailable."); } });
    renderApp(<AccuracyPage />, { user: reviewer });
    expect(await screen.findByRole("heading", { name: "Could not load the accuracy check" })).toBeInTheDocument();
    expect(screen.getByText("The service is temporarily unavailable.")).toBeInTheDocument();
  });
});
