import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import type { OfferCheck, OfferData, OfferOptions, OfferTemplate, OfferView } from "@/lib/api/types";
import { httpError, mockApi, renderApp, reviewer, submitter } from "@/test/render";

import { checksSentence, formatFigure, industryNote, offerStatus, usage } from "./format";
import OfferBuilderPage from "./OfferBuilderPage";
import OffersPage from "./OffersPage";
import TemplatePage from "./TemplatePage";

const NOTE = "The builder enforces the federal rules listed in its checks. It does not cover state law.";

const options: OfferOptions = {
  tiers: [{ key: "no_fee", label: "No annual fee" }, { key: "mid_fee", label: "Annual fee under $150" }],
  card_types: [{ key: "cash_back", label: "Cash back" }, { key: "points", label: "Points" }, { key: "none", label: "No rewards" }],
  fields: [
    { key: "purchase_apr_low", label: "Purchase APR, lowest", unit: "percent", min: 0.01, max: 99, limit: "Under 36% for covered servicemembers", citation: "32 CFR 232.4" },
    { key: "late_fee_max", label: "Late payment fee, up to", unit: "usd", min: 0, max: 1000, limit: "$41 at most; $30 for a first late payment", citation: "12 CFR 1026.52(b)(1)(ii)" },
    { key: "grace_days", label: "Days to pay without interest", unit: "days", min: 1, max: 60, limit: "At least 21 days", citation: "12 CFR 1026.5(b)(2)(ii)" },
    { key: "rewards.rate", label: "Rewards on every purchase", unit: "rate", min: 0, max: 10, limit: "", citation: "" },
    { key: "rewards.bonus_amount", label: "Welcome bonus", unit: "amount", min: 0, max: 1_000_000, limit: "Leave at 0 for none", citation: "" },
    { key: "intro_purchase.apr", label: "Introductory APR on purchases", unit: "percent", min: 0, max: 99, limit: "", citation: "" },
    { key: "intro_purchase.months", label: "Months it lasts", unit: "months", min: 1, max: 60, limit: "At least 6 months", citation: "12 CFR 1026.55(b)(1)" },
  ],
  check_groups: [{ key: "limits", label: "Pricing limits" }, { key: "disclosures", label: "Required disclosures" }, { key: "wording", label: "Marketing wording" }, { key: "confirm", label: "For a person to confirm" }],
  template_version: "2026.1",
  rules_version: "2026.1",
  ai_available: true,
  note: NOTE,
};

const data: OfferData = {
  product: { name: "Acme Cash", issuer: "Acme Financial", card_type: "cash_back", tier: "no_fee", prescreened: false },
  pricing: { purchase_apr_low: 19.99, late_fee_max: 30, grace_days: 25 },
  features: {
    intro_purchase: { enabled: false, apr: 0, months: 12 },
    intro_bt: { enabled: false, apr: 0, months: 12 },
    rewards: { rate: 1.5, bonus_amount: 0, bonus_spend: 500, bonus_days: 90 },
  },
  wording: {},
  copy: { headline: "", opening: "", ai_drafted: false },
};

const passing: OfferCheck[] = [
  { key: "late_fee", group: "limits", label: "Late payment fee", status: "pass", detail: "$30 is within the $30 limit.", citation: "12 CFR 1026.52(b)(1)(ii)", fields: ["late_fee_max"] },
  { key: "block:t_late_fee", group: "disclosures", label: "Rates and fees table: Late payment fee", status: "pass", detail: "Present, with every figure filled in.", citation: "12 CFR 1026.60(b)(9)", fields: [] },
  { key: "confirm:state", group: "confirm", label: "State law and your own policies", status: "confirm", detail: "Only the federal rules listed here are checked.", citation: "", fields: [] },
];
const failingFee: OfferCheck = { ...passing[0]!, status: "fail", detail: "$45 is over the $41 limit. Lower it to $41 or less." };

function view(over: Partial<OfferView["offer"]> = {}, checks: OfferCheck[] = passing): OfferView {
  const fail = checks.filter((check) => check.status === "fail").length;
  return {
    offer: {
      id: "o1", name: "Acme Cash", status: "draft", data, template_version: "2026.1", rules_version: "2026.1", created_by_name: "Sam Submitter",
      created_at: "2026-03-01T09:00:00+00:00", updated_at: "2026-03-02T09:00:00+00:00", submission_id: null, submission_status: null, approval: null,
      editable: true, can_reopen: false, ...over,
    },
    document: {
      name: "Acme Cash", issuer: "Acme Financial",
      sections: [
        { key: "letter", title: "Offer letter", blocks: [{ key: "letter_annual_fee", title: "Annual fee", label: "", parent: "", group: "", requirement: "required", citation: "12 CFR 1026.16(b)(1)(iii)", text: "No annual fee.", source: "template", incomplete: false }] },
        { key: "table", title: "Rates and fees table", blocks: [
          { key: "t_grace", title: "Grace period", label: "How to Avoid Paying Interest on Purchases", parent: "", group: "Interest Rates and Interest Charges", requirement: "required", citation: "12 CFR 1026.60(b)(5)", text: "Your due date is at least 25 days after the close of each billing cycle.", source: "template", incomplete: false },
          { key: "t_late_fee", title: "Late payment fee", label: "Late Payment", parent: "Penalty Fees", group: "Fees", requirement: "required", citation: "12 CFR 1026.60(b)(9)", text: "Up to $30", source: "template", incomplete: false },
        ] },
      ],
    },
    checks,
    summary: { pass: checks.filter((check) => check.status === "pass").length, fail, confirm: checks.filter((check) => check.status === "confirm").length, total: checks.length, ready: fail === 0 },
    choices: [{
      block: "t_grace", title: "Grace period", chosen: "at_least", citation: "12 CFR 1026.60(b)(5)",
      options: [
        { key: "at_least", label: "At least", text: "Your due date is at least 25 days after the close of each billing cycle.", incomplete: false, source: "template", usage: { issuers: 3, of: 5 } },
        { key: "minimum_of", label: "A minimum of", text: "Your due date will be a minimum of 25 days after the close of each billing cycle.", incomplete: false, source: "template", usage: { issuers: 0, of: 5 } },
      ],
    }],
    industry: { fields: { late_fee_max: { median: 40, low: 29, high: 41, cards: 6, scope: "tier" } }, as_of: "2026-03-02T05:00:00+00:00" },
  };
}

const openBuilder = (routes: Parameters<typeof mockApi>[0], user = submitter) => {
  const calls = mockApi({ "GET /offers/options": () => options, "GET /offers/o1": () => view(), ...routes });
  renderApp(<OfferBuilderPage />, { user, at: "/offers/o1", path: "/offers/:id" });
  return calls;
};
const step = (name: string) => fireEvent.click(screen.getByRole("button", { name: new RegExp(`^\\d\\s*${name}$`) }));

describe("formatting", () => {
  it("writes figures the way people read them", () => {
    expect(formatFigure("percent", 19.99)).toBe("19.99%");
    expect(formatFigure("percent", 5)).toBe("5%");
    expect(formatFigure("usd", 40)).toBe("$40");
    expect(formatFigure("usd", 0.5)).toBe("$0.50");
    expect(formatFigure("usd", 2000)).toBe("$2,000");
    expect(formatFigure("days", 25)).toBe("25 days");
  });
  it("says where an industry figure comes from, and nothing when issuers do not publish it", () => {
    const field = options.fields[1]!;
    expect(industryNote(field, { median: 40, low: 29, high: 41, cards: 6, scope: "tier" })).toBe("Industry median $40 (6 cards in this tier)");
    expect(industryNote(field, { median: 40, low: 29, high: 41, cards: 1, scope: "all" })).toBe("Industry median $40 (1 card across all tiers)");
    expect(industryNote(field, undefined)).toBe("");
  });
  it("sums up the checks and how issuers word a clause", () => {
    expect(checksSentence({ fail: 2, confirm: 4, pass: 30 })).toBe("2 checks fail. 4 items need a person to confirm.");
    expect(checksSentence({ fail: 0, confirm: 1, pass: 30 })).toBe("All 30 automatic checks pass. 1 item needs a person to confirm.");
    expect(usage({ issuers: 3, of: 5 })).toBe("Worded this way by 3 of 5 issuers read");
    expect(usage({ issuers: 0, of: 5 })).toBe("No issuer read words it this way");
    expect(usage({})).toBe("");
  });
  it("names where an offer stands", () => {
    expect(offerStatus({ status: "draft", submission_status: null }).text).toBe("Draft");
    expect(offerStatus({ status: "submitted", submission_status: "pending" }).text).toBe("Awaiting review");
    expect(offerStatus({ status: "submitted", submission_status: "approved" })).toEqual({ text: "Approved", tone: "good" });
    expect(offerStatus({ status: "submitted", submission_status: null }).text).toBe("Sent for review");
  });
});

describe("OffersPage", () => {
  const row = { id: "o1", name: "Acme Cash", status: "draft" as const, tier: "no_fee" as const, created_by_name: "Sam Submitter", updated_at: "2026-03-02T09:00:00+00:00", submission_id: null, submission_status: null };

  it("lists offers with where each stands, and says what the builder does not cover", async () => {
    mockApi({
      "GET /offers/options": () => options,
      "GET /offers": () => ({ offers: [row, { ...row, id: "o2", name: "Acme Travel", status: "submitted", submission_id: "s1", submission_status: "approved" }] }),
    });
    renderApp(<OffersPage />);
    expect(await screen.findByRole("link", { name: "Acme Cash" })).toHaveAttribute("href", "/offers/o1");
    expect(within(screen.getByRole("link", { name: "Acme Travel" }).closest("tr")!).getByText("Approved")).toBeInTheDocument();
    expect(within(screen.getByRole("link", { name: "Acme Cash" }).closest("tr")!).getByText("Draft")).toBeInTheDocument();
    expect(await screen.findByText(NOTE)).toBeInTheDocument();
  });

  it("starts a new offer from a name, a rewards type and a tier", async () => {
    const calls = mockApi({ "GET /offers/options": () => options, "GET /offers": () => ({ offers: [] }), "POST /offers": () => view({ id: "o9" }) });
    renderApp(<OffersPage />, { user: submitter, at: "/offers", path: "/offers" });
    expect(await screen.findByText("No offers yet")).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole("button", { name: "Start a new offer" })[0]!);
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Start the offer" }));
    expect(await within(dialog).findByText("Give the card a name.")).toBeInTheDocument();
    fireEvent.change(within(dialog).getByLabelText("Card name"), { target: { value: " Acme Points " } });
    await waitFor(() => expect(within(dialog).getByRole("option", { name: "Points" })).toBeInTheDocument());
    fireEvent.change(within(dialog).getByLabelText("Rewards"), { target: { value: "points" } });
    fireEvent.change(within(dialog).getByLabelText("Tier"), { target: { value: "mid_fee" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Start the offer" }));
    expect(await screen.findByText("other page: /offers")).toBeInTheDocument();     // moved on to the new offer
    expect(calls.find((call) => call.method === "POST")?.body).toEqual({ name: "Acme Points", tier: "mid_fee", card_type: "points" });
  });
});

describe("OfferBuilderPage", () => {
  it("shows each price with the industry figure and its legal limit, and refuses one over the limit", async () => {
    const calls = openBuilder({ "POST /offers/o1": () => view({}, [failingFee, ...passing.slice(1)]) });
    expect(await screen.findByRole("heading", { level: 1, name: "Acme Cash" })).toBeInTheDocument();
    const aside = screen.getByRole("complementary", { name: "Checks" });
    expect(within(aside).getByText("All 2 automatic checks pass. 1 item needs a person to confirm.")).toBeInTheDocument();

    step("Pricing");
    const fee = screen.getByLabelText("Late payment fee, up to");
    expect(fee).toHaveValue("30");
    expect(fee).toHaveAccessibleDescription(/Industry median \$40 \(6 cards in this tier\)/);
    expect(fee).toHaveAccessibleDescription(/Limit: \$41 at most; \$30 for a first late payment \(12 CFR 1026\.52\(b\)\(1\)\(ii\)\)/);

    fireEvent.change(fee, { target: { value: "$45" } });
    expect(within(aside).getByText("Checking your changes…")).toBeInTheDocument();
    await waitFor(() => expect(calls.some((call) => call.method === "POST")).toBe(true), { timeout: 3000 });
    const sent = calls.find((call) => call.method === "POST")!.body as { data: OfferData };
    expect(sent.data.pricing.late_fee_max).toBe(45);

    // The refusal is on the field and in the checks beside the form.
    await waitFor(() => expect(fee).toBeInvalid());
    expect(fee).toHaveAccessibleDescription("$45 is over the $41 limit. Lower it to $41 or less.");
    expect(within(aside).getByText("1 check fails. 1 item needs a person to confirm.")).toBeInTheDocument();

    step("Check and send");
    expect(screen.getByRole("button", { name: "Send for review" })).toBeDisabled();
    expect(screen.getByText(/Fix what fails first/)).toBeInTheDocument();
  });

  it("an emptied price is saved as not entered", async () => {
    const calls = openBuilder({ "POST /offers/o1": () => view() });
    await screen.findByRole("heading", { level: 1, name: "Acme Cash" });
    step("Pricing");
    fireEvent.change(screen.getByLabelText("Days to pay without interest"), { target: { value: "" } });
    await waitFor(() => expect(calls.some((call) => call.method === "POST")).toBe(true), { timeout: 3000 });
    expect((calls.find((call) => call.method === "POST")!.body as { data: OfferData }).data.pricing.grace_days).toBeNull();
  });

  it("lets the writer pick a wording, seeing how issuers word it, and take an AI draft", async () => {
    const calls = openBuilder({
      "POST /offers/o1": () => view(),
      "POST /offers/o1/draft-copy": () => ({ headline: "Rewards on every purchase", opening: "Earn 1.5% cash back on everything you buy." }),
    });
    await screen.findByRole("heading", { level: 1, name: "Acme Cash" });
    step("Features and wording");
    const grace = screen.getByRole("group", { name: "Grace period" });
    expect(within(grace).getByText("Worded this way by 3 of 5 issuers read")).toBeInTheDocument();
    expect(within(grace).getAllByRole("radio")[0]).toBeChecked();
    fireEvent.click(within(grace).getByRole("radio", { name: /a minimum of 25 days/ }));
    expect(within(grace).getAllByRole("radio")[1]).toBeChecked();      // at once, before the save returns
    await waitFor(() => expect(calls.filter((call) => call.method === "POST" && call.path === "/offers/o1").length).toBe(1), { timeout: 3000 });
    expect((calls.find((call) => call.path === "/offers/o1" && call.method === "POST")!.body as { data: OfferData }).data.wording).toEqual({ t_grace: "minimum_of" });

    await waitFor(() => expect(screen.getByRole("button", { name: "Draft with AI" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "Draft with AI" }));
    await waitFor(() => expect(screen.getByLabelText(/^Headline/)).toHaveValue("Rewards on every purchase"));
    expect(screen.getByLabelText(/^Opening/)).toHaveAccessibleDescription(/Drafted by AI/);
    await waitFor(() => expect(calls.filter((call) => call.method === "POST" && call.path === "/offers/o1").length).toBe(2), { timeout: 3000 });
    const saved = calls.filter((call) => call.path === "/offers/o1" && call.method === "POST")[1]!.body as { data: OfferData };
    expect(saved.data.copy).toEqual({ headline: "Rewards on every purchase", opening: "Earn 1.5% cash back on everything you buy.", ai_drafted: true });
  });

  it("says why an AI draft was thrown away", async () => {
    openBuilder({ "POST /offers/o1/draft-copy": () => { throw httpError(502, "The AI draft was discarded because it did not pass the wording checks."); } });
    await screen.findByRole("heading", { level: 1, name: "Acme Cash" });
    step("Features and wording");
    fireEvent.click(screen.getByRole("button", { name: "Draft with AI" }));
    expect(await screen.findByText("The AI draft was discarded because it did not pass the wording checks.")).toBeInTheDocument();
    expect(screen.getByLabelText(/^Headline/)).toHaveValue("");
  });

  it("shows every check and the offer, then sends it to the review queue", async () => {
    const calls = openBuilder({ "POST /offers/o1/submit": () => view({ status: "submitted", editable: false, submission_id: "s1", submission_status: "pending" }) });
    await screen.findByRole("heading", { level: 1, name: "Acme Cash" });
    step("Check and send");
    const limits = screen.getByRole("region", { name: "Pricing limits" });
    expect(within(limits).getByText("1 passes")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "For a person to confirm" })).getByText("State law and your own policies")).toBeInTheDocument();
    const offer = screen.getByRole("article", { name: "The offer as it will read" });
    expect(within(offer).getByRole("rowheader", { name: "Late Payment" })).toBeInTheDocument();
    expect(within(offer).getByText("Up to $30")).toBeInTheDocument();
    expect(screen.getByText(NOTE)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Send for review" }));
    expect(await screen.findByText("With the reviewers")).toBeInTheDocument();
    expect(calls.some((call) => call.path === "/offers/o1/submit")).toBe(true);
    expect(screen.getByRole("link", { name: "Open the review" })).toHaveAttribute("href", "/submissions/s1");
    expect(screen.queryByRole("button", { name: "Send for review" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Download PDF draft" })).toBeInTheDocument();
  });

  it("a rejected offer can be reopened, and an approved one exports without the draft mark", async () => {
    const calls = mockApi({
      "GET /offers/options": () => options,
      "GET /offers/o1": () => view({ status: "submitted", editable: false, can_reopen: true, submission_id: "s1", submission_status: "rejected" }),
      "POST /offers/o1/reopen": () => view(),
      "GET /offers/o2": () => view({ id: "o2", status: "submitted", editable: false, submission_id: "s2", submission_status: "approved", approval: { by: "Riley Reviewer", at: "2026-03-05T10:00:00+00:00" } }),
    });
    const first = renderApp(<OfferBuilderPage />, { user: submitter, at: "/offers/o1", path: "/offers/:id" });
    expect(await screen.findByText("Rejected by the reviewers")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reopen as a draft" }));
    expect(await screen.findByRole("button", { name: "Delete draft" })).toBeInTheDocument();
    expect(calls.some((call) => call.path === "/offers/o1/reopen")).toBe(true);
    first.unmount();

    renderApp(<OfferBuilderPage />, { user: submitter, at: "/offers/o2", path: "/offers/:id" });
    expect(await screen.findByText(/Approved by Riley Reviewer on/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Download PDF" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Reopen as a draft" })).not.toBeInTheDocument();
  });

  it("says so when the offer cannot be loaded", async () => {
    mockApi({ "GET /offers/options": () => options, "GET /offers/o1": () => { throw httpError(404, "Offer not found."); } });
    renderApp(<OfferBuilderPage />, { at: "/offers/o1", path: "/offers/:id" });
    expect(await screen.findByText("Offer not found.")).toBeInTheDocument();
  });
});

describe("TemplatePage", () => {
  const template: OfferTemplate = {
    version: "2026.1", rules_version: "2026.1", note: NOTE, wording_as_of: "2026-03-02T05:00:00+00:00",
    sections: [{
      key: "table", title: "Rates and fees table",
      blocks: [
        { key: "t_grace", title: "Grace period", requirement: "required", citation: "12 CFR 1026.60(b)(5)", why: "How to avoid paying interest must be stated.", when: "", house: true, needs: ["grace_days"], free_text: false, chosen_by_pricing: false,
          variants: [{ key: "at_least", label: "At least", text: "Your due date is at least {grace_days} days after the close of each billing cycle.", usage: { issuers: 3, of: 5 } }],
          house_wordings: [{ id: "w1", text: "You have {grace_days} days to pay in full.", created_by_name: "Riley Reviewer", created_at: "2026-03-01T09:00:00+00:00", problem: "" }] },
        { key: "t_cfpb", title: "Consumer Financial Protection Bureau reference", requirement: "required", citation: "12 CFR 1026.60(b)(15)", why: "", when: "", house: false, needs: [], free_text: false, chosen_by_pricing: false,
          variants: [{ key: "standard", label: "Model wording", text: "To learn more about factors to consider when applying for or using a credit card, visit the website of the Consumer Financial Protection Bureau.", usage: {} }], house_wordings: [] },
      ],
    }],
  };

  it("shows each block with whether it is required, the rule, and how issuers word it", async () => {
    mockApi({ "GET /offers/template": () => template });
    renderApp(<TemplatePage />, { user: submitter });
    const block = (await screen.findByRole("heading", { name: "Grace period" })).closest("li")!;
    expect(within(block).getByText("Required")).toBeInTheDocument();
    expect(within(block).getByText("12 CFR 1026.60(b)(5)")).toBeInTheDocument();
    expect(within(block).getByText(/Worded this way by 3 of 5 issuers read/)).toBeInTheDocument();
    expect(within(block).getByText("You have {grace_days} days to pay in full.")).toBeInTheDocument();
    expect(screen.getByText(NOTE)).toBeInTheDocument();
    // Only reviewers manage the organisation's own wording.
    expect(screen.queryByRole("button", { name: /Add your wording/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Remove your wording/ })).not.toBeInTheDocument();
  });

  it("lets a reviewer add wording where the regulation leaves room, and shows why one is refused", async () => {
    let refuse = true;
    const calls = mockApi({
      "GET /offers/template": () => template,
      "POST /offers/wordings": () => {
        if (refuse) throw httpError(400, "The wording must include {grace_days}, so the figure cannot be left out.");
        return { id: "w2" };
      },
    });
    renderApp(<TemplatePage />, { user: reviewer });
    expect(await screen.findByRole("button", { name: "Add your wording for Grace period" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add your wording for Consumer Financial Protection Bureau reference" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Add your wording for Grace period" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByLabelText("Wording")).toHaveAccessibleDescription(/must include \{grace_days\}/);
    fireEvent.change(within(dialog).getByLabelText("Wording"), { target: { value: "Pay in full each month to avoid interest." } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add wording" }));
    expect(await within(dialog).findByText("The wording must include {grace_days}, so the figure cannot be left out.")).toBeInTheDocument();
    refuse = false;
    fireEvent.change(within(dialog).getByLabelText("Wording"), { target: { value: "Pay in full within {grace_days} days to avoid interest." } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add wording" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(calls.filter((call) => call.method === "POST").at(-1)?.body).toEqual({ block_key: "t_grace", text: "Pay in full within {grace_days} days to avoid interest." });
  });
});
