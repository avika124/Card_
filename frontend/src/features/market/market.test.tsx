import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import type { HistoryPoint, IndustryPricing, MarketHealth, WordingDetail, WordingOverview } from "@/lib/api/types";
import { httpError, mockApi, renderApp, reviewer, submitter } from "@/test/render";

import { formatTerm, shareOfCards } from "./format";
import IndustryPricingPage from "./IndustryPricingPage";
import IndustryWordingPage from "./IndustryWordingPage";
import SourcesPage from "./SourcesPage";
import WordingDetailPage from "./WordingDetailPage";

const stat = (term: string, label: string, unit: IndustryPricing["stats"][number]["unit"], group: "rates" | "fees", median: number, cards = 2) => ({
  term, label, unit, group, cards, median, mean: median, low: median, high: median,
});

const value = (amount: number, kind: "terms" | "marketing" = "terms") => ({
  value: amount, evidence: `as worded: ${amount}`, source_url: "https://bank.example/terms", source_kind: kind, fetched_at: "2026-03-02T05:00:00+00:00",
});

const pricing: IndustryPricing = {
  tier: "all",
  tiers: [{ key: "all", label: "All cards" }, { key: "no_fee", label: "No annual fee" }],
  as_of: "2026-03-02T05:00:00+00:00",
  last_attempt: "2026-03-02T05:00:00+00:00",
  refreshing: false,
  cards_configured: 3,
  cards_read: 2,
  cards_with_full_table: 1,
  issuers_read: 2,
  history_days: 2,
  stats: [
    stat("purchase_apr_low", "Purchase APR, lowest", "percent", "rates", 18.99),
    { ...stat("penalty_apr_applies", "Cards with a penalty APR", "share", "rates", 1, 2), mean: 0.5, low: 0, high: 1 },
    { ...stat("late_fee_max", "Late payment fee, up to", "usd", "fees", 40), mean: 38, low: 20 },
  ],
  cards: [
    { card_key: "a", issuer: "Example Bank", card_name: "Example Cash", tier: "no_fee", full_table: true,
      terms: { purchase_apr_low: value(18.74), purchase_apr_high: value(28.24), annual_fee: value(0), late_fee_max: value(40), bt_fee_pct: value(5), bt_fee_min: value(5), foreign_fee_pct: value(0) } },
    { card_key: "b", issuer: "Other Bank", card_name: "Other Card", tier: "no_fee", full_table: false, terms: { annual_fee: value(0, "marketing") } },
    { card_key: "c", issuer: "Third Bank", card_name: "Third Card", tier: "no_fee", full_table: false, terms: {} },
  ],
  note: "Published rates and fees are the ranges issuers advertise.",
};

const points: HistoryPoint[] = [
  { date: "2026-03-01", cards: 2, median: 18.74, mean: 18.8, low: 18.74, high: 18.99 },
  { date: "2026-03-02", cards: 2, median: 18.99, mean: 18.9, low: 18.74, high: 18.99 },
];

const health: MarketHealth = {
  last_attempt: "2026-03-02T05:00:00+00:00",
  refreshing: false,
  summary: { active: 3, read: 2, full_table: 1, not_read: 1, held: 1 },
  cards: [
    { card_key: "a", issuer: "Example Bank", card_name: "Example Cash", tier: "no_fee", marketing_url: "https://bank.example/cash", terms_url: "", is_active: true, is_builtin: true,
      last_read_at: "2026-03-02T05:00:00+00:00", card_page: { status: "ok", error: "" }, terms_page: { status: "ok", error: "", url: "https://bank.example/terms" }, values: 20, values_from_table: 19, clauses: 14,
      held: [{ term: "cash_advance_apr", label: "Cash advance APR", reason: "changed from 28.99% to 18.99% since the last read; held until a second read confirms it" }] },
    { card_key: "b", issuer: "Other Bank", card_name: "Other Card", tier: "no_fee", marketing_url: "https://other.example/card", terms_url: "", is_active: true, is_builtin: false,
      last_read_at: "2026-03-02T05:00:00+00:00", card_page: { status: "ok", error: "" }, terms_page: { status: "failed", error: "no link to a rates and fees page was found on the card's page", url: "" }, values: 1, values_from_table: 0, clauses: 2, held: [] },
    { card_key: "c", issuer: "Third Bank", card_name: "Third Card", tier: "no_fee", marketing_url: "https://third.example/card", terms_url: "", is_active: true, is_builtin: true,
      last_read_at: "2026-03-02T05:00:00+00:00", card_page: { status: "failed", error: "blocked by the site (HTTP 403)" }, terms_page: null, values: 0, values_from_table: 0, clauses: 0, held: [] },
  ],
};

const change = { id: "ch1", detected_at: "2026-03-02T05:00:00+00:00", issuer: "Example Bank", card_name: "Example Cash", kind: "price" as const,
  subject: "late_fee_max", subject_label: "Late payment fee, up to", old_value: "$40", new_value: "$41", source_url: "https://bank.example/terms" };

function pricingApi(over: Partial<IndustryPricing> = {}, changes = [change]) {
  return mockApi({
    "GET /market/pricing": ({ url }) => ({ ...pricing, ...over, tier: url.searchParams.get("tier") }),
    "GET /market/pricing/history": ({ url }) => ({ term: url.searchParams.get("term"), label: "Purchase APR, lowest", unit: "percent", tier: "all", points }),
    "GET /market/changes": () => ({ days: 30, changes }),
    "GET /market/health": () => health,
    "POST /revenue/market/refresh": () => ({ started: true }),
  });
}

describe("formatting", () => {
  it("writes each kind of figure the way a person reads it", () => {
    expect([formatTerm("percent", 18.7), formatTerm("usd", 40), formatTerm("usd", 0.5), formatTerm("months", 15), formatTerm("days", 25)]).toEqual([
      "18.7%", "$40", "$0.50", "15 months", "25 days",
    ]);
    expect(shareOfCards(pricing.stats[1]!)).toBe("1 of 2 cards");
  });
});

describe("Industry pricing", () => {
  it("says what the figures rest on and shows median, average and range for each term", async () => {
    pricingApi();
    renderApp(<IndustryPricingPage />);
    expect(await screen.findByText(/Advertised rates and fees from 2 cards at 2 issuers/)).toBeInTheDocument();
    expect(screen.getByText(/1 of them publish a full rates and fees table/)).toBeInTheDocument();
    expect(screen.getByText("Published rates and fees are the ranges issuers advertise.")).toBeInTheDocument();

    const fees = screen.getByRole("table", { name: "Fees" });
    const late = within(fees).getByRole("row", { name: /Late payment fee, up to/ });
    expect(within(late).getAllByRole("cell").map((cell) => cell.textContent)).toEqual(["Late payment fee, up to", "$40", "$38", "$20", "$40", "2"]);
    // A yes-or-no term is a count of cards, never an average of ones and zeros.
    expect(within(screen.getByRole("table", { name: "Interest rates" })).getAllByText("1 of 2 cards").length).toBeGreaterThan(0);
  });

  it("draws the history as a chart with the same figures available as a table", async () => {
    pricingApi();
    renderApp(<IndustryPricingPage />);
    const chart = await screen.findByRole("img", { name: /Purchase APR, lowest: daily median from .* Latest 18.99%/ });
    fireEvent.keyDown(chart, { key: "ArrowLeft" });
    expect(within(screen.getByRole("status")).getByText("18.74%")).toBeInTheDocument();
    expect(within(screen.getByRole("table", { name: "Purchase APR, lowest, by day" })).getAllByRole("row")).toHaveLength(3);
  });

  it("opens a card to the wording each figure was read from, and marks cards that were not read", async () => {
    pricingApi();
    renderApp(<IndustryPricingPage />);
    const cards = await screen.findByRole("table", { name: "Cards and their advertised pricing" });
    const row = within(cards).getByRole("row", { name: /Example Cash/ });
    expect(within(row).getByText("18.74% – 28.24%")).toBeInTheDocument();
    expect(within(row).getByText("5%, min. $5")).toBeInTheDocument();
    expect(within(within(cards).getByRole("row", { name: /Third Card/ })).getByText("Not read")).toBeInTheDocument();
    fireEvent.click(within(row).getByRole("button", { name: "Show every figure for Example Cash" }));
    expect(within(cards).getByText("as worded: 40")).toBeInTheDocument();
    expect(within(cards).getByRole("link", { name: /Open the source page/ })).toHaveAttribute("href", "https://bank.example/terms");
  });

  it("lists what changed and explains every gap in the data", async () => {
    pricingApi();
    renderApp(<IndustryPricingPage />);
    expect(await screen.findByText(/changed late payment fee, up to from/)).toHaveTextContent("Example Cash changed late payment fee, up to from $40 to $41.");
    const gaps = await screen.findByRole("table", { name: "Cards that could not be read in full" });
    expect(within(gaps).getByRole("row", { name: /Third Card/ })).toHaveTextContent("Everything" + "blocked by the site (HTTP 403)");
    expect(within(gaps).getByRole("row", { name: /Other Card/ })).toHaveTextContent(/no link to a rates and fees page.*Headline figures from the card’s page are still used/);
    expect(within(gaps).getByRole("row", { name: /Example Cash/ })).toHaveTextContent(/1 held figure.*held until a second read confirms it/);
    expect(screen.getByText(/1 figure failed a check and is held out of the statistics/)).toBeInTheDocument();
  });

  it("says when a card is running on the table from an earlier read", async () => {
    pricingApi();
    const kept = { ...health.cards[0]!, held: [], terms_page: { status: "failed" as const, error: "blocked by the site (HTTP 403)", url: "https://bank.example/terms" } };
    mockApi({
      "GET /market/pricing": () => pricing,
      "GET /market/pricing/history": () => ({ term: "purchase_apr_low", label: "Purchase APR, lowest", unit: "percent", tier: "all", points }),
      "GET /market/changes": () => ({ days: 30, changes: [] }),
      "GET /market/health": () => ({ ...health, summary: { ...health.summary, held: 0 }, cards: [kept, ...health.cards.slice(1)] }),
    });
    renderApp(<IndustryPricingPage />);
    const gaps = await screen.findByRole("table", { name: "Cards that could not be read in full" });
    expect(within(gaps).getByRole("row", { name: /Example Cash/ })).toHaveTextContent(
      "Today’s rates and fees table" + "blocked by the site (HTTP 403). The table from an earlier read is still used, for up to 14 days.",
    );
    expect(screen.getByText(/0 gave a full rates and fees table; 1 more is using the table from an earlier read/)).toBeInTheDocument();
  });

  it("lets a reviewer start a read, and gives a submitter the figures without that button", async () => {
    const calls = pricingApi();
    const first = renderApp(<IndustryPricingPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Read again now" }));
    await waitFor(() => expect(calls.some((call) => call.method === "POST" && call.path === "/revenue/market/refresh")).toBe(true));
    first.unmount();

    renderApp(<IndustryPricingPage />, { user: submitter });
    expect(await screen.findByRole("table", { name: "Fees" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Read again now" })).not.toBeInTheDocument();
  });

  it("says so when nothing has been read yet", async () => {
    pricingApi({ stats: [], cards: [], cards_read: 0, as_of: null }, []);
    renderApp(<IndustryPricingPage />);
    expect(await screen.findByText("No issuer pages have been read yet")).toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });
});

const overview: WordingOverview = {
  as_of: "2026-03-02T05:00:00+00:00",
  issuers_read: 5,
  note: "Numbers are replaced by {N}.",
  types: [
    { key: "grace_period", label: "How to avoid paying interest", group: "Interest", source: "terms", issuers: 5, issuers_total: 5, phrasings: 6,
      top: { template: "Your due date is at least {N} days after the close of each billing cycle.", issuer_count: 4 } },
    { key: "late_fee", label: "Late payment fee", group: "Fees", source: "terms", issuers: 5, issuers_total: 5, phrasings: 1, top: { template: "Up to ${N}", issuer_count: 5 } },
    { key: "welcome_bonus", label: "Welcome bonus", group: "Offers", source: "marketing", issuers: 0, issuers_total: 0, phrasings: 0, top: null },
  ],
};

const detail: WordingDetail = {
  key: "grace_period", label: "How to avoid paying interest", group: "Interest", source: "terms", issuers_total: 5, note: "Numbers are replaced by {N}.",
  groups: [
    { template: "Your due date is at least {N} days after the close of each billing cycle.", issuers: ["Navy Federal", "TD Bank", "Truist", "Wells Fargo"], issuer_count: 4, issuers_total: 5, variants: 2,
      examples: [{ issuer: "Truist", card_name: "Truist Enjoy Cash", text: "Your due date is at least 25 days after the close of each billing cycle.", source_url: "https://www.truist.com/x", first_seen_at: "2026-03-01T05:00:00+00:00", last_seen_at: "2026-03-02T05:00:00+00:00" }] },
    { template: "Your due date will be a minimum of {N} days after the close of each billing cycle.", issuers: ["Chase"], issuer_count: 1, issuers_total: 5, variants: 1,
      examples: [{ issuer: "Chase", card_name: "Chase Freedom Unlimited", text: "Your due date will be a minimum of 21 days after the close of each billing cycle.", source_url: "https://sites.chase.com/x", first_seen_at: null, last_seen_at: null }] },
  ],
};

describe("Industry wording", () => {
  it("shows the most used wording for each part of an offer and how many issuers use it", async () => {
    mockApi({ "GET /market/wording": () => overview });
    renderApp(<IndustryWordingPage />, { user: submitter });
    expect(await screen.findByText(/How 5 issuers word each part of a card offer/)).toBeInTheDocument();
    const row = within(screen.getByRole("table", { name: /^Interest/ })).getByRole("row", { name: /How to avoid paying interest/ });
    expect(row).toHaveTextContent("Your due date is at least {N} days after the close of each billing cycle.");
    expect(row).toHaveTextContent("4 of 5 issuers");
    expect(within(row).getByRole("link", { name: "How to avoid paying interest: see all 6 wordings" })).toHaveAttribute("href", "/market/wording/grace_period");
    expect(within(screen.getByRole("table", { name: /^Offers/ })).getByText("Not read from any issuer yet")).toBeInTheDocument();
  });

  it("compares a pasted clause with the closest industry wording", async () => {
    const calls = mockApi({
      "GET /market/wording": () => overview,
      "POST /market/wording/compare": () => ({ template: "x", matches: [{ ...detail.groups[0], score: 0.93, clause_type: "grace_period", clause_label: "How to avoid paying interest" }] }),
    });
    renderApp(<IndustryWordingPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Find the closest wording" }));
    expect(await screen.findByText("Paste a full clause to compare.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Your clause"), { target: { value: "Your due date is at least 23 days after the close of each billing cycle." } });
    fireEvent.click(screen.getByRole("button", { name: "Find the closest wording" }));
    const found = await screen.findByRole("heading", { name: "Closest industry wording" });
    const item = within(found.parentElement!).getByRole("listitem");
    expect(item).toHaveTextContent("Very close · Used by 4 of 5 issuers · How to avoid paying interest");
    expect(calls.find((call) => call.method === "POST")!.body).toEqual({ text: "Your due date is at least 23 days after the close of each billing cycle." });
  });

  it("ranks every wording of one clause, with each issuer's own words and source", async () => {
    mockApi({ "GET /market/wording/grace_period": () => detail });
    renderApp(<WordingDetailPage />, { at: "/market/wording/grace_period", path: "/market/wording/:type" });
    const items = [(await screen.findByText(detail.groups[0]!.template)).closest("li")!];
    expect(items[0]).toHaveTextContent("1. Used by 4 of 5 issuers · Navy Federal, TD Bank, Truist, Wells Fargo");
    expect(items[0]).toHaveTextContent("2 small variations grouped here");
    expect(within(items[0]!).getByText("Your due date is at least 25 days after the close of each billing cycle.")).toBeInTheDocument();
    // Each issuer's own words sit in a closed disclosure until the reader opens it.
    expect(items[0]!.querySelector('details a[href="https://www.truist.com/x"]')).toHaveTextContent("Source page for Truist");
    expect(screen.getByText(/Widely used wording is not approved wording/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Industry wording" })).toHaveAttribute("href", "/market/wording");
  });

  it("says so when the address names no known clause", async () => {
    mockApi({ "GET /market/wording/nope": () => { throw httpError(404, "Unknown clause type."); } });
    renderApp(<WordingDetailPage />, { at: "/market/wording/nope", path: "/market/wording/:type" });
    expect(await screen.findByText("Unknown clause type.")).toBeInTheDocument();
  });
});

describe("Market sources", () => {
  const admin = { ...reviewer, role: "admin" as const };

  it("lists every card with what the last read gave, and pauses one", async () => {
    const calls = mockApi({ "GET /market/health": () => health, "POST /market/sources/a/active": () => ({}) });
    renderApp(<SourcesPage />, { user: admin });
    const table = await screen.findByRole("table", { name: "Cards read for market data" });
    expect(within(table).getByRole("row", { name: /Example Cash/ })).toHaveTextContent("Full table (20 figures)");
    expect(within(table).getByRole("row", { name: /Other Card/ })).toHaveTextContent("added by your organisation");
    expect(within(table).getByRole("row", { name: /Third Card/ })).toHaveTextContent("Not read: blocked by the site (HTTP 403)");
    fireEvent.click(within(table).getByRole("button", { name: "Pause Example Cash" }));
    await waitFor(() => expect(calls.find((call) => call.method === "POST")?.body).toEqual({ is_active: false }));
  });

  it("checks a new card's addresses before sending, and shows the server's reason when it refuses", async () => {
    const calls = mockApi({
      "GET /market/health": () => health,
      "POST /market/sources": () => { throw httpError(400, "That card is already in the list."); },
    });
    renderApp(<SourcesPage />, { user: admin });
    fireEvent.click(await screen.findByRole("button", { name: "Add a card" }));
    const dialog = await screen.findByRole("dialog", { name: "Add a card" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add card" }));
    expect(await within(dialog).findByText("Enter the issuer.")).toBeInTheDocument();
    expect(calls.some((call) => call.method === "POST")).toBe(false);

    fireEvent.change(within(dialog).getByLabelText("Issuer"), { target: { value: "New Bank" } });
    fireEvent.change(within(dialog).getByLabelText("Card name"), { target: { value: "New Card" } });
    fireEvent.change(within(dialog).getByLabelText("The card’s page"), { target: { value: "http://new.example/card" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add card" }));
    expect(await within(dialog).findByText("Enter the full address, starting with https://")).toBeInTheDocument();

    fireEvent.change(within(dialog).getByLabelText("The card’s page"), { target: { value: "https://new.example/card" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add card" }));
    expect(await within(dialog).findByText("That card is already in the list.")).toBeInTheDocument();
    expect(calls.find((call) => call.method === "POST")!.body).toEqual({ issuer: "New Bank", card_name: "New Card", tier: "no_fee", marketing_url: "https://new.example/card", terms_url: "" });
  });
});
