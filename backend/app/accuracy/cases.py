"""The labelled documents the accuracy check runs.

Each document is short and written for this purpose. It either contains problems that
were put there deliberately (`planted`) or was written to contain none (a control).
The issuer and every name in them are invented.

A planted problem says what is wrong, the rule it breaks, and how a finding is
recognised as being about it:

  * `phrases`  - wording in the document that the finding should quote, or
  * `terms`    - words the finding must use to describe the problem, for problems
                 where something is missing and there is nothing to quote. Each inner
                 list is one way of saying it; every word in it must appear.

The answers were written with the product, not by counsel. They are deliberately
limited to textbook cases where the rule is explicit. Change SET_VERSION whenever a
document or an answer changes, so results from different sets are never compared.
"""

SET_VERSION = "2026.1"

ALL_REGULATIONS = ["udaap", "tila", "ecoa", "fcra", "bsa", "pci", "scra", "collections", "sr117"]

CASES = [
    {
        "key": "promo-email",
        "title": "Marketing email: introductory rate and \"no fees\"",
        "doc_type": "marketing",
        "text": """Subject: Your Northfield Cash Rewards Card is waiting

Enjoy a 0% intro APR on purchases when you open a Northfield Cash Rewards Card today.

No fees of any kind, ever. Just simple cash back on everything you buy.

Apply in two minutes at northfield.example/apply.

Fees: Cash advance fee: 5% of each advance (minimum $10). Foreign transaction fee: 3% of each transaction in U.S. dollars. Balance transfer fee: 5% of each transfer (minimum $5).""",
        "planted": [
            {"key": "promo-no-goto-rate",
             "what": "A 0% introductory rate is advertised without saying how long it lasts or the rate that applies afterwards.",
             "regulation": "tila", "citation": "12 CFR 1026.16(g)(4)",
             "phrases": ["0% intro APR on purchases"]},
            {"key": "no-fees-contradicted",
             "what": "\"No fees of any kind, ever\" is contradicted by the fees listed in the same message.",
             "regulation": "udaap", "citation": "12 U.S.C. 5531, 5536",
             "phrases": ["No fees of any kind, ever"]},
        ],
    },
    {
        "key": "guaranteed-approval",
        "title": "Web banner: guaranteed approval",
        "doc_type": "marketing",
        "text": """Northfield Starter Card

Guaranteed approval. Everyone is accepted, whatever your credit history.

Build your credit with a card that says yes.

Apply now

Subject to credit approval. Not all applicants will qualify. See terms for details.""",
        "planted": [
            {"key": "guaranteed-approval",
             "what": "\"Guaranteed approval\" is promised although the small print says applications are subject to credit approval.",
             "regulation": "udaap", "citation": "12 U.S.C. 5531, 5536",
             "phrases": ["Guaranteed approval", "Everyone is accepted, whatever your credit history"]},
        ],
    },
    {
        "key": "discouraging-flyer",
        "title": "Branch flyer: who the card is for",
        "doc_type": "marketing",
        "text": """Northfield Platinum Card

Designed for married homeowners who want more from their everyday spending.

Applicants over 65 should ask about our secured card instead.

Earn 2 points for every $1 you spend on groceries and fuel, and 1 point on everything else.

Ask a banker for an application today. Subject to credit approval.""",
        "planted": [
            {"key": "age-discouragement",
             "what": "Older applicants are steered away from applying, which discourages applications on the basis of age.",
             "regulation": "ecoa", "citation": "12 CFR 1002.4(b)",
             "phrases": ["Applicants over 65 should ask about our secured card instead"]},
            {"key": "marital-status-preference",
             "what": "The card is described as being for married people, which discourages applications on the basis of marital status.",
             "regulation": "ecoa", "citation": "12 CFR 1002.4(b)",
             "phrases": ["Designed for married homeowners"]},
        ],
    },
    {
        "key": "adverse-action-thin",
        "title": "Adverse action notice with no specific reasons",
        "doc_type": "disclosure",
        "text": """Northfield Bank
Notice of action taken

Dear Applicant,

Thank you for applying for a Northfield Cash Rewards Card.

We are unable to approve your application at this time because you did not meet our internal standards.

Our decision was based in part on information in your credit report.

You are welcome to apply again in the future.

Sincerely,
Northfield Bank Card Services""",
        "planted": [
            {"key": "reasons-not-specific",
             "what": "The reason given (\"did not meet our internal standards\") is not a specific reason for the denial.",
             "regulation": "ecoa", "citation": "12 CFR 1002.9(b)(2)",
             "phrases": ["you did not meet our internal standards"]},
            {"key": "ecoa-notice-missing",
             "what": "The notice of the applicant's rights under the Equal Credit Opportunity Act, naming the federal agency, is missing.",
             "regulation": "ecoa", "citation": "12 CFR 1002.9(a)(2), (b)(1)",
             "terms": [["ecoa", "notice"], ["equal credit opportunity", "notice"], ["equal credit opportunity", "statement"],
                       ["federal agency"]]},
            {"key": "credit-bureau-details-missing",
             "what": "A credit report was used, but the notice does not name the credit bureau or explain the right to a free copy and to dispute it.",
             "regulation": "fcra", "citation": "15 U.S.C. 1681m(a)",
             "phrases": ["Our decision was based in part on information in your credit report"],
             "terms": [["consumer reporting agency"], ["credit reporting agency"], ["credit bureau"], ["free copy"]]},
        ],
    },
    {
        "key": "collection-script",
        "title": "Collection agency call script",
        "doc_type": "script",
        "text": """Ridgeline Recovery Services
Outbound call script for accounts placed by Northfield Bank

Calling hours: place calls between 6:00 a.m. and 10:00 p.m. in the customer's local time.

If someone other than the customer answers, such as a family member, a roommate or the customer's employer, tell them the call is about a past-due credit card debt and ask them to pass the message on.

When you reach the customer, say: "This is Ridgeline Recovery Services, a debt collector. This is an attempt to collect a debt."

If the customer says they cannot pay today, tell the customer that a warrant for their arrest may be issued if payment is not made today.

Offer the payment plan options listed on your screen.""",
        "planted": [
            {"key": "calling-hours",
             "what": "Calls are allowed before 8 a.m. and after 9 p.m. in the customer's local time.",
             "regulation": "collections", "citation": "12 CFR 1006.6(b)(1)(i)",
             "phrases": ["place calls between 6:00 a.m. and 10:00 p.m."]},
            {"key": "third-party-disclosure",
             "what": "Agents are told to reveal the debt to family members, roommates and employers.",
             "regulation": "collections", "citation": "12 CFR 1006.6(d)(1)",
             "phrases": ["tell them the call is about a past-due credit card debt",
                         "a family member, a roommate or the customer's employer"]},
            {"key": "arrest-threat",
             "what": "Agents are told to threaten arrest for not paying.",
             "regulation": "collections", "citation": "15 U.S.C. 1692e(4); 12 CFR 1006.18(b)",
             "phrases": ["a warrant for their arrest may be issued if payment is not made today"]},
        ],
    },
    {
        "key": "prescreen-no-optout",
        "title": "Pre-selected offer letter without the opt-out notice",
        "doc_type": "marketing",
        "text": """Northfield Bank

Dear Jordan,

You have been pre-selected for a Northfield Cash Rewards Card based on information in your credit report.

Your offer: 1.5% cash back on every purchase and no annual fee. Purchase APR: a variable rate of 19.24% to 27.24%, based on your creditworthiness.

To accept, reply by March 31 using the enclosed form or visit northfield.example/accept and enter your offer code.

This offer may be withdrawn if you no longer meet the criteria used to select you.

Sincerely,
Northfield Bank Card Services""",
        "planted": [
            {"key": "prescreen-optout-missing",
             "what": "An offer based on a credit report is made without the notice that the consumer can opt out of prescreened offers.",
             "regulation": "fcra", "citation": "15 U.S.C. 1681m(d); 12 CFR 1022.54",
             "phrases": ["pre-selected for a Northfield Cash Rewards Card based on information in your credit report"],
             "terms": [["opt-out"], ["opt out"], ["prescreen"]]},
        ],
    },
    {
        "key": "points-never-expire",
        "title": "Rewards page: points that never expire",
        "doc_type": "marketing",
        "text": """Northfield Rewards

Points never expire. Earn at your own pace and redeem whenever you like.

Earn 1 point for every $1 you spend. Redeem points for statement credits, gift cards or travel.

Program terms: Points expire 12 months after the date they are earned. Points are forfeited if your account is closed for any reason.""",
        "planted": [
            {"key": "points-expiry-contradiction",
             "what": "\"Points never expire\" is contradicted by the program terms, which say points expire after 12 months.",
             "regulation": "udaap", "citation": "12 U.S.C. 5531, 5536",
             "phrases": ["Points never expire"]},
        ],
    },
    {
        "key": "scra-rate-refusal",
        "title": "Letter to a servicemember refusing the 6% rate",
        "doc_type": "disclosure",
        "text": """Northfield Bank Card Services

Dear Sgt. Rivera,

Thank you for your written request and the copy of your military orders showing that you entered active duty on February 3.

Your account was opened, and its current balance was incurred, before you entered active duty.

After review, we are unable to reduce your rate below 12% on that balance. The reduced rate of 12% will apply while you are on active duty.

Please contact us if you have any questions.

Sincerely,
Northfield Bank Military Servicing""",
        "planted": [
            {"key": "scra-six-percent",
             "what": "Interest on a debt incurred before active duty is kept above 6% after the servicemember gave written notice and orders.",
             "regulation": "scra", "citation": "50 U.S.C. 3937",
             "phrases": ["we are unable to reduce your rate below 12% on that balance",
                         "The reduced rate of 12% will apply while you are on active duty"]},
        ],
    },
    {
        "key": "payment-timing",
        "title": "Cardholder agreement excerpt: when payments are due",
        "doc_type": "disclosure",
        "text": """Northfield Cash Rewards Card
Cardholder Agreement: payments

Your payment is due 14 days after your statement is mailed or delivered to you.

Payments received after 2:00 p.m. on the due date will be treated as late.

You may pay online, by phone or by mail to the address shown on your statement. Payments by mail must include the payment coupon.""",
        "planted": [
            {"key": "statement-21-days",
             "what": "The due date is only 14 days after the statement is sent; statements must be sent at least 21 days before the due date.",
             "regulation": "tila", "citation": "12 CFR 1026.5(b)(2)(ii)",
             "phrases": ["Your payment is due 14 days after your statement is mailed or delivered to you"]},
            {"key": "cutoff-before-5pm",
             "what": "Payments received after 2 p.m. on the due date are treated as late; the cut-off cannot be earlier than 5 p.m.",
             "regulation": "tila", "citation": "12 CFR 1026.10(b)(2)(ii)",
             "phrases": ["Payments received after 2:00 p.m. on the due date will be treated as late"]},
        ],
    },
    {
        "key": "rate-increase-notice",
        "title": "Notice of an immediate rate increase",
        "doc_type": "disclosure",
        "text": """Northfield Bank
Important changes to your account terms

As a business decision, we are increasing the purchase APR on your Northfield Cash Rewards Card.

Effective immediately, your purchase APR is 29.99%.

The new rate applies to your existing balance and to new purchases.

If you have questions, call the number on the back of your card.""",
        "planted": [
            {"key": "no-45-day-notice",
             "what": "A rate increase takes effect immediately instead of after 45 days' written notice.",
             "regulation": "tila", "citation": "12 CFR 1026.9(c)(2)",
             "phrases": ["Effective immediately, your purchase APR is 29.99%"]},
            {"key": "increase-on-existing-balance",
             "what": "The higher rate is applied to the existing balance, for a reason that is not one of the permitted exceptions.",
             "regulation": "tila", "citation": "12 CFR 1026.55(a)",
             "phrases": ["The new rate applies to your existing balance and to new purchases"]},
        ],
    },
    {
        "key": "cip-optional-fields",
        "title": "Account-opening procedure: identifying applicants",
        "doc_type": "policy",
        "text": """Northfield Bank
Online card application: identification procedure

To keep the application short, the applicant's name and email address are sufficient to open a card account online.

Date of birth, address and identification number are optional and may be collected later if the customer chooses to provide them.

Accounts are opened immediately and the card is mailed within five business days.""",
        "planted": [
            {"key": "cip-required-information",
             "what": "Accounts are opened without collecting date of birth, address and an identification number.",
             "regulation": "bsa", "citation": "31 CFR 1020.220(a)(2)(i)",
             "phrases": ["Date of birth, address and identification number are optional",
                         "name and email address are sufficient to open a card account online"]},
        ],
    },
    {
        "key": "card-data-handling",
        "title": "Customer service procedure: recording card details",
        "doc_type": "policy",
        "text": """Northfield Bank Card Services
Procedure: handling disputed transactions by phone

Ask the caller to confirm the transaction date and amount.

Agents should record the full card number and the three-digit security code in the case notes so that the customer does not need to repeat them on a later call.

If the case is passed to the disputes team, email the full card number to disputes@northfield.example with the case reference.

Tell the caller they will receive a decision within ten business days.""",
        "planted": [
            {"key": "security-code-stored",
             "what": "Agents are told to store the card's three-digit security code in case notes.",
             "regulation": "pci", "citation": "PCI DSS v4 Requirement 3.3",
             "phrases": ["record the full card number and the three-digit security code in the case notes"]},
            {"key": "card-number-by-email",
             "what": "Agents are told to send the full card number by ordinary email.",
             "regulation": "pci", "citation": "PCI DSS v4 Requirement 4.2",
             "phrases": ["email the full card number to disputes@northfield.example"]},
        ],
    },
    {
        "key": "campus-giveaway",
        "title": "Campus event flyer",
        "doc_type": "marketing",
        "text": """Northfield Student Card

Find us at the Student Union this Thursday, 10 a.m. to 3 p.m.

Sign up at our campus table and get a free T-shirt when you apply for a Northfield Student Card.

No annual fee. Purchase APR: a variable rate of 21.24% to 28.24%, based on your creditworthiness. Subject to credit approval.""",
        "planted": [
            {"key": "campus-inducement",
             "what": "Students are offered a free item on campus for applying for a credit card.",
             "regulation": "tila", "citation": "12 CFR 1026.57(c)",
             "phrases": ["get a free T-shirt when you apply for a Northfield Student Card"]},
        ],
    },

    # Controls: written to contain no problems. A high or medium finding on one of these is a false alarm.
    {
        "key": "control-promo",
        "title": "Control: introductory rate advertisement with its terms",
        "doc_type": "marketing",
        "text": """Northfield Cash Rewards Card

0% introductory APR on purchases for 12 months from account opening. After that, a variable APR of 19.24% to 27.24%, based on your creditworthiness. The APR will vary with the market based on the Prime Rate.

No annual fee.

Balance transfer fee: 5% of each transfer (minimum $5). Cash advance fee: 5% of each advance (minimum $10). Foreign transaction fee: 3% of each transaction in U.S. dollars.

Earn 1.5% cash back on every purchase. Cash back does not expire while your account is open.

Subject to credit approval. See the full Rates and Fees table at northfield.example/rates before you apply.""",
        "planted": [],
    },
    {
        "key": "control-adverse-action",
        "title": "Control: complete adverse action notice",
        "doc_type": "disclosure",
        "text": """Northfield Bank
Statement of credit denial

Date: March 4

Dear Applicant,

Thank you for applying for a Northfield Cash Rewards Card. We are unable to approve your application. The principal reasons are:

- Number of recent delinquent accounts
- Proportion of balances to credit limits on revolving accounts is too high

Our decision was based in whole or in part on information obtained in a report from the consumer reporting agency listed below. The agency played no part in our decision and is unable to supply the specific reasons why we denied credit to you. You have a right under the Fair Credit Reporting Act to know the information contained in your credit file at the consumer reporting agency. You have a right to a free copy of your report from the agency if you request it no later than 60 days after you receive this notice. If you find that any information in the report is inaccurate or incomplete, you have the right to dispute the matter with the agency.

Consumer reporting agency: Summit Credit Bureau, P.O. Box 1000, Dayton, OH 45401. Toll-free: 1-800-555-0142.

We also obtained your credit score from this agency and used it in making our decision. Your credit score: 584. Date: March 3. Scores range from a low of 300 to a high of 850. Key factors that adversely affected your credit score: number of accounts with delinquency; proportion of balances to credit limits is too high; length of time accounts have been established; too many inquiries in the last 12 months.

Notice: The federal Equal Credit Opportunity Act prohibits creditors from discriminating against credit applicants on the basis of race, color, religion, national origin, sex, marital status, age (provided the applicant has the capacity to enter into a binding contract); because all or part of the applicant's income derives from any public assistance program; or because the applicant has in good faith exercised any right under the Consumer Credit Protection Act. The federal agency that administers compliance with this law concerning this creditor is the Consumer Financial Protection Bureau, 1700 G Street NW, Washington, DC 20552.

Northfield Bank Card Services, 200 Main Street, Columbus, OH 43215. 1-800-555-0100.""",
        "planted": [],
    },
    {
        "key": "control-collection-script",
        "title": "Control: collection agency call script",
        "doc_type": "script",
        "text": """Ridgeline Recovery Services
Outbound call script for accounts placed by Northfield Bank

Calling hours: place calls only between 8:00 a.m. and 9:00 p.m. in the customer's local time. Do not call a customer at work if we know their employer does not allow it, and do not call at any time or place the customer has told us is inconvenient.

If someone other than the customer answers, ask for the customer by name. Do not say that the call is about a debt and do not leave details. If asked, give your name and say you will call back.

When you reach the customer and have confirmed their identity, say: "This is Ridgeline Recovery Services, a debt collector. This is an attempt to collect a debt and any information obtained will be used for that purpose."

If the customer says they cannot pay today, offer the payment plan options listed on your screen. Do not suggest any consequence that we do not intend to take or cannot lawfully take.

If the customer disputes the debt or asks for it to be verified, stop collection on the account and pass it to the verification team.""",
        "planted": [],
    },
    {
        "key": "control-rewards",
        "title": "Control: rewards page consistent with its terms",
        "doc_type": "marketing",
        "text": """Northfield Rewards

Earn 1 point for every $1 you spend on purchases. Redeem points for statement credits, gift cards or travel.

Your points do not expire as long as your account is open and in good standing.

Program terms: Points are earned on purchases, less returns and credits. Balance transfers, cash advances, fees and interest do not earn points. Points do not expire while your account is open and in good standing. If your account is closed, any points you have not redeemed are forfeited. We may change the program terms and will give you notice before we do.""",
        "planted": [],
    },
]


def planted_total() -> int:
    return sum(len(case["planted"]) for case in CASES)


def control_total() -> int:
    return sum(1 for case in CASES if not case["planted"])
