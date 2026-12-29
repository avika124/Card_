"""The offer template: an ordered list of blocks.

Each block records whether it is required, the rule that requires it, and its wording.
Wording that a regulation prescribes is fixed. Where issuers word a clause in more than
one accepted way the block offers variants, and an organisation may add its own approved
wording for those blocks.

The rates and fees table follows the tabular format of 12 CFR 1026.60 (model form G-10(A)
in Appendix G to Regulation Z).

Changing a block's wording, requirement or citation is a change of TEMPLATE_VERSION: every
offer records the version it was built from.
"""
from dataclasses import dataclass, field
from typing import Callable, Optional

TEMPLATE_VERSION = "2026.1"

SECTIONS = [
    ("letter", "Offer letter"),
    ("table", "Rates and fees table"),
    ("below", "Below the table"),
    ("rewards", "Rewards summary"),
    ("notices", "Notices"),
]

UDAAP = "12 U.S.C. 5531, 5536"

VARIABLE_RATE = "This APR will vary with the market based on the Prime Rate."


@dataclass(frozen=True)
class Variant:
    key: str
    label: str
    text: str


@dataclass(frozen=True)
class Block:
    key: str
    section: str
    title: str
    requirement: str                      # required | conditional | recommended | optional
    citation: str = ""
    why: str = ""
    variants: tuple = ()                  # the first is the default
    when: Optional[Callable] = None       # offer -> bool; None means always
    when_text: str = ""                   # the condition, in words
    label: str = ""                       # row heading in the table
    parent: str = ""                      # "Transaction Fees" or "Penalty Fees"
    group: str = ""                       # table group heading
    clause_type: str = ""                 # the industry wording type this block corresponds to
    house: bool = False                   # an organisation may add its own approved wording
    needs: tuple = ()                     # variables any wording of this block must contain
    free_text: str = ""                   # key under offer["copy"] for blocks the writer fills in
    choose: Optional[Callable] = None     # offer -> variant key, for wording that follows from the pricing
    fields: tuple = field(default_factory=tuple)


def _has_rewards(offer): return offer["product"]["card_type"] != "none" and (offer["features"]["rewards"]["rate"] or 0) > 0
def _cash(offer): return _has_rewards(offer) and offer["product"]["card_type"] == "cash_back"
def _points(offer): return _has_rewards(offer) and offer["product"]["card_type"] == "points"
def _bonus(offer): return _has_rewards(offer) and (offer["features"]["rewards"]["bonus_amount"] or 0) > 0
def _intro_purchase(offer): return bool(offer["features"]["intro_purchase"]["enabled"])
def _intro_bt(offer): return bool(offer["features"]["intro_bt"]["enabled"])
def _any_intro(offer): return _intro_purchase(offer) or _intro_bt(offer)
def _prescreened(offer): return bool(offer["product"]["prescreened"])
def _not_prescreened(offer): return not _prescreened(offer)
def _zero(key): return lambda offer: "none" if not (offer["pricing"].get(key) or 0) else "standard"


RATES, FEES = "Interest Rates and Interest Charges", "Fees"

BLOCKS = (
    # ── Offer letter ─────────────────────────────────────────────────────────
    Block("headline", "letter", "Headline", "optional", free_text="headline",
          why="Your own words. Figures in it are compared with the offer, and the reviewer reads it."),
    Block("opening", "letter", "Opening paragraph", "optional", free_text="opening",
          why="Your own words. Figures in it are compared with the offer, and the reviewer reads it."),
    Block("letter_rewards_cash", "letter", "How rewards are earned", "conditional", UDAAP,
          "A rewards claim must say what is earned and on what.", when=_cash, when_text="The card earns cash back",
          clause_type="rewards_earn", house=True, needs=("reward_rate",), variants=(
              Variant("unlimited", "Unlimited", "Earn unlimited {reward_rate} cash back on every purchase."),
              Variant("no_limit", "No limit", "Earn {reward_rate} cash back on every purchase, with no limit on how much you can earn."),
          )),
    Block("letter_rewards_points", "letter", "How rewards are earned", "conditional", UDAAP,
          "A rewards claim must say what is earned and on what.", when=_points, when_text="The card earns points",
          clause_type="rewards_earn", house=True, needs=("reward_points",), variants=(
              Variant("per_dollar", "Per dollar", "Earn {reward_points} for every $1 you spend on purchases."),
          )),
    Block("letter_bonus", "letter", "Welcome bonus", "conditional", UDAAP,
          "A bonus must state what has to be spent and by when, next to the bonus.", when=_bonus,
          when_text="The offer has a welcome bonus", clause_type="welcome_bonus", house=True,
          needs=("bonus", "bonus_spend", "bonus_days"), variants=(
              Variant("earn_after", "Earn after you spend",
                      "Earn {bonus} after you spend {bonus_spend} on purchases in the first {bonus_days} days from account opening."),
              Variant("spend_and_earn", "Spend and earn",
                      "Spend {bonus_spend} on purchases in the first {bonus_days} days from account opening and earn {bonus}."),
          )),
    Block("letter_intro_purchase", "letter", "Introductory rate on purchases", "conditional", "12 CFR 1026.16(g)",
          "An advertised introductory rate must be called introductory, and say how long it lasts and the rate "
          "that applies afterwards, next to the rate.", when=_intro_purchase,
          when_text="The offer has an introductory rate on purchases", clause_type="intro_offer", variants=(
              Variant("standard", "Standard",
                      "{intro_apr} introductory APR on purchases for the first {intro_months} months from account "
                      "opening. After that, a variable APR of {purchase_apr}."),
          )),
    Block("letter_intro_bt", "letter", "Introductory rate on balance transfers", "conditional", "12 CFR 1026.16(g)",
          "An advertised introductory rate must be called introductory, and say how long it lasts and the rate "
          "that applies afterwards, next to the rate.", when=_intro_bt,
          when_text="The offer has an introductory rate on balance transfers", clause_type="intro_offer", variants=(
              Variant("standard", "Standard",
                      "{intro_bt_apr} introductory APR on balance transfers for the first {intro_bt_months} months "
                      "from account opening. After that, a variable APR of {bt_apr}. A balance transfer fee applies: "
                      "see the Rates and Fees table."),
          )),
    Block("letter_annual_fee", "letter", "Annual fee", "required", "12 CFR 1026.16(b)(1)(iii)",
          "An advertisement that states a rate or a fee must also state any membership fee.",
          choose=_zero("annual_fee"), variants=(
              Variant("standard", "Fee", "{annual_fee} annual fee."),
              Variant("none", "None", "No annual fee."),
          )),
    Block("letter_see_table", "letter", "Pointer to the rates and fees", "required", "12 CFR 1026.16(b)(1)",
          "An advertisement that states a rate or a fee must also give the annual percentage rates and the "
          "other charges. The table that travels with this letter does so.", variants=(
              Variant("standard", "Standard",
                      "See the Rates and Fees table for the annual percentage rates, fees and other costs of this card."),
          )),
    Block("letter_approval", "letter", "Credit approval", "recommended", UDAAP,
          "Tells the reader the offer is not a promise of credit or of the lowest rate.", when=_not_prescreened,
          when_text="The offer is not prescreened", variants=(
              Variant("standard", "Standard",
                      "This offer is subject to credit approval. Your APR and credit line will depend on your "
                      "creditworthiness."),
          )),
    Block("letter_prescreen", "letter", "Prescreen opt-out (short notice)", "conditional",
          "15 U.S.C. 1681m(d); 12 CFR 1022.54(c)(1)",
          "A prescreened offer must carry a short opt-out notice on the first page, and the long notice elsewhere.",
          when=_prescreened, when_text="The offer is sent to a prescreened list", variants=(
              Variant("standard", "Model notice",
                      "You can choose to stop receiving \"prescreened\" offers of credit from this and other companies "
                      "by calling toll-free 1-888-5-OPTOUT (1-888-567-8688). See PRESCREEN & OPT-OUT NOTICE below for "
                      "more information about prescreened offers."),
          )),

    # ── Rates and fees table ─────────────────────────────────────────────────
    Block("t_purchase_apr", "table", "Purchase APR", "required", "12 CFR 1026.60(b)(1)",
          "The rate for purchases, that it varies, and any introductory rate with how long it lasts.",
          label="Annual Percentage Rate (APR) for Purchases", group=RATES,
          choose=lambda offer: "intro" if _intro_purchase(offer) else "standard", variants=(
              Variant("standard", "Standard", "{purchase_apr}. " + VARIABLE_RATE),
              Variant("intro", "With an introductory rate",
                      "{intro_apr} introductory APR for the first {intro_months} months from account opening. "
                      "After that, your APR will be {purchase_apr}. " + VARIABLE_RATE),
          )),
    Block("t_bt_apr", "table", "Balance transfer APR", "required", "12 CFR 1026.60(b)(1)",
          "The rate for balance transfers, that it varies, and any introductory rate with how long it lasts.",
          label="APR for Balance Transfers", group=RATES,
          choose=lambda offer: "intro" if _intro_bt(offer) else "standard", variants=(
              Variant("standard", "Standard", "{bt_apr}. " + VARIABLE_RATE),
              Variant("intro", "With an introductory rate",
                      "{intro_bt_apr} introductory APR for the first {intro_bt_months} months from account opening. "
                      "After that, your APR will be {bt_apr}. " + VARIABLE_RATE),
          )),
    Block("t_cash_apr", "table", "Cash advance APR", "required", "12 CFR 1026.60(b)(1)",
          "The rate for cash advances and that it varies.", label="APR for Cash Advances", group=RATES, variants=(
              Variant("standard", "Standard", "{cash_apr}. " + VARIABLE_RATE),
          )),
    Block("t_penalty_apr", "table", "Penalty APR", "required", "12 CFR 1026.60(b)(1)(iv); 12 CFR 1026.55(b)(4)",
          "Whether a penalty rate exists, what triggers it and how long it lasts. A rate on existing balances "
          "may rise only after a payment is more than 60 days late, and must come back down after six on-time "
          "payments.", label="Penalty APR and When It Applies", group=RATES,
          choose=_zero("penalty_apr"), variants=(
              Variant("standard", "Penalty rate",
                      "{penalty_apr}. This APR may be applied to your account if you make a payment that is more than "
                      "60 days late. How Long Will the Penalty APR Apply? If your APRs are increased for this reason, "
                      "the Penalty APR will apply until you make six consecutive minimum payments when due."),
              Variant("none", "None", "None"),
          )),
    Block("t_grace", "table", "Grace period", "required", "12 CFR 1026.60(b)(5)",
          "How long the reader has to pay without interest on purchases.",
          label="How to Avoid Paying Interest on Purchases", group=RATES, clause_type="grace_period", house=True,
          needs=("grace_days",), variants=(
              Variant("at_least", "At least",
                      "Your due date is at least {grace_days} days after the close of each billing cycle. We will not "
                      "charge you interest on purchases if you pay your entire balance by the due date each month."),
              Variant("minimum_of", "A minimum of",
                      "Your due date will be a minimum of {grace_days} days after the close of each billing cycle. We "
                      "will not charge you interest on new purchases if you pay your entire balance by the due date "
                      "each month."),
          )),
    Block("t_min_interest", "table", "Minimum interest charge", "required", "12 CFR 1026.60(b)(3)",
          "A minimum interest charge above $1.00 must be in the table.", label="Minimum Interest Charge",
          group=RATES, choose=_zero("min_interest_charge"), variants=(
              Variant("standard", "Charge", "If you are charged interest, the charge will be no less than {min_interest}."),
              Variant("none", "None", "None"),
          )),
    Block("t_cfpb", "table", "Consumer Financial Protection Bureau reference", "required", "12 CFR 1026.60(b)(15)",
          "The table must point to the Bureau's website.",
          label="For Credit Card Tips from the Consumer Financial Protection Bureau", group=RATES, variants=(
              Variant("standard", "Model wording",
                      "To learn more about factors to consider when applying for or using a credit card, visit the "
                      "website of the Consumer Financial Protection Bureau at http://www.consumerfinance.gov/learnmore."),
          )),
    Block("t_annual_fee", "table", "Annual fee", "required", "12 CFR 1026.60(b)(2)",
          "Any fee for having the account.", label="Annual Fee", group=FEES, choose=_zero("annual_fee"), variants=(
              Variant("standard", "Fee", "{annual_fee}"),
              Variant("none", "None", "None"),
          )),
    Block("t_bt_fee", "table", "Balance transfer fee", "required", "12 CFR 1026.60(b)(11)",
          "Any fee for transferring a balance.", label="Balance Transfer", parent="Transaction Fees", group=FEES,
          clause_type="bt_fee", choose=_zero("bt_fee_pct"), variants=(
              Variant("standard", "Greater of",
                      "Either {bt_fee_min} or {bt_fee_pct} of the amount of each transfer, whichever is greater."),
              Variant("none", "None", "None"),
          )),
    Block("t_ca_fee", "table", "Cash advance fee", "required", "12 CFR 1026.60(b)(8)",
          "Any fee for a cash advance.", label="Cash Advance", parent="Transaction Fees", group=FEES,
          clause_type="cash_advance_fee", choose=_zero("cash_advance_fee_pct"), variants=(
              Variant("standard", "Greater of",
                      "Either {ca_fee_min} or {ca_fee_pct} of the amount of each cash advance, whichever is greater."),
              Variant("none", "None", "None"),
          )),
    Block("t_foreign_fee", "table", "Foreign transaction fee", "required", "12 CFR 1026.60(b)(4)",
          "Any charge for making a purchase, including one made in another currency.", label="Foreign Transaction",
          parent="Transaction Fees", group=FEES, clause_type="foreign_fee", choose=_zero("foreign_fee_pct"), variants=(
              Variant("standard", "Percentage", "{foreign_fee_pct} of each transaction in U.S. dollars."),
              Variant("none", "None", "None"),
          )),
    Block("t_late_fee", "table", "Late payment fee", "required", "12 CFR 1026.60(b)(9); 12 CFR 1026.52(b)",
          "Any fee for paying late, which may not be more than the limit on penalty fees.", label="Late Payment",
          parent="Penalty Fees", group=FEES, clause_type="late_fee", choose=_zero("late_fee_max"), variants=(
              Variant("standard", "Up to", "Up to {late_fee}"),
              Variant("none", "None", "None"),
          )),
    Block("t_overlimit", "table", "Over-the-limit fee", "required", "12 CFR 1026.60(b)(10); 12 CFR 1026.56",
          "An over-the-limit fee needs the customer's opt-in. This template does not charge one.",
          label="Over-the-Credit-Limit", parent="Penalty Fees", group=FEES, variants=(
              Variant("none", "None", "None"),
          )),
    Block("t_returned_fee", "table", "Returned payment fee", "required", "12 CFR 1026.60(b)(12); 12 CFR 1026.52(b)",
          "Any fee for a returned payment, which may not be more than the limit on penalty fees.",
          label="Returned Payment", parent="Penalty Fees", group=FEES, clause_type="returned_payment_fee",
          choose=_zero("returned_payment_fee_max"), variants=(
              Variant("standard", "Up to", "Up to {returned_fee}"),
              Variant("none", "None", "None"),
          )),

    # ── Below the table ──────────────────────────────────────────────────────
    Block("b_balance", "below", "How the balance is calculated", "required",
          "12 CFR 1026.60(b)(6); 12 CFR 1026.54",
          "The name of the balance method goes directly below the table. Charging interest on a previous "
          "cycle's balance (two-cycle billing) is prohibited, so the template does not offer it.",
          clause_type="balance_calculation", variants=(
              Variant("standard", "Average daily balance",
                      "How We Will Calculate Your Balance: We use a method called \"average daily balance (including "
                      "new purchases).\""),
          )),
    Block("b_loss_intro", "below", "Loss of the introductory rate", "conditional",
          "12 CFR 1026.60(b)(1)(iv)(B); 12 CFR 1026.55(b)(4)",
          "If an introductory rate can end early, the table must say when and what rate applies instead. It may "
          "end early only after a payment is more than 60 days late.", when=_any_intro,
          when_text="The offer has an introductory rate", clause_type="loss_of_intro_apr", variants=(
              Variant("standard", "Standard",
                      "Loss of Introductory APR: We may end your introductory APR and apply the {after_intro} if you "
                      "make a payment that is more than 60 days late."),
          )),

    # ── Rewards summary ──────────────────────────────────────────────────────
    Block("r_earn_cash", "rewards", "What counts as a purchase", "recommended", UDAAP,
          "Says which transactions earn rewards, so the claim in the letter is not misleading.", when=_cash,
          when_text="The card earns cash back", variants=(
              Variant("standard", "Standard",
                      "You earn {reward_rate} cash back on purchases. Purchases do not include balance transfers, cash "
                      "advances, travelers checks, money orders, wire transfers, lottery tickets, casino gaming chips "
                      "or similar cash-like transactions, or interest and fees."),
          )),
    Block("r_earn_points", "rewards", "What counts as a purchase", "recommended", UDAAP,
          "Says which transactions earn rewards, so the claim in the letter is not misleading.", when=_points,
          when_text="The card earns points", variants=(
              Variant("standard", "Standard",
                      "You earn {reward_points} for every $1 of purchases. Purchases do not include balance transfers, "
                      "cash advances, travelers checks, money orders, wire transfers, lottery tickets, casino gaming "
                      "chips or similar cash-like transactions, or interest and fees."),
          )),
    Block("r_bonus", "rewards", "Welcome bonus terms", "conditional", UDAAP,
          "The full condition for the bonus, so the reader can tell whether they will qualify.", when=_bonus,
          when_text="The offer has a welcome bonus", variants=(
              Variant("standard", "Standard",
                      "To qualify for {bonus}, you must spend {bonus_spend} on purchases within {bonus_days} days of "
                      "account opening. One bonus per new account."),
          )),
    Block("r_standing", "rewards", "Account in good standing", "recommended", UDAAP,
          "Says when rewards can be lost.", when=_has_rewards, when_text="The card earns rewards", variants=(
              Variant("standard", "Standard",
                      "Your account must be open and in good standing to earn and redeem rewards."),
          )),

    # ── Notices ──────────────────────────────────────────────────────────────
    Block("n_prescreen", "notices", "Prescreen opt-out (long notice)", "conditional",
          "15 U.S.C. 1681m(d); 12 CFR 1022.54(c)(2)",
          "A prescreened offer must explain that it is based on the reader's credit report and how to opt out.",
          when=_prescreened, when_text="The offer is sent to a prescreened list", variants=(
              Variant("standard", "Model notice",
                      "PRESCREEN & OPT-OUT NOTICE: This \"prescreened\" offer of credit is based on information in your "
                      "credit report indicating that you meet certain criteria. This offer is not guaranteed if you do "
                      "not meet our criteria. If you do not want to receive prescreened offers of credit from this and "
                      "other companies, call the consumer reporting agencies toll-free, 1-888-5-OPTOUT "
                      "(1-888-567-8688); or write: Equifax Options, P.O. Box 740123, Atlanta, GA 30374; Experian Opt "
                      "Out, P.O. Box 919, Allen, TX 75013; TransUnion Opt Out Request, P.O. Box 505, Woodlyn, PA 19094."),
          )),
)

BY_KEY = {block.key: block for block in BLOCKS}


def applies(block: Block, offer: dict) -> bool:
    return block.when is None or bool(block.when(offer))


def describe(block: Block) -> dict:
    """A block as the template screen shows it."""
    return {
        "key": block.key, "section": block.section, "title": block.title, "label": block.label,
        "requirement": block.requirement, "citation": block.citation, "why": block.why,
        "when": block.when_text, "house": block.house, "needs": list(block.needs),
        "free_text": bool(block.free_text), "clause_type": block.clause_type,
        "chosen_by_pricing": block.choose is not None,
        "variants": [{"key": variant.key, "label": variant.label, "text": variant.text} for variant in block.variants],
    }
