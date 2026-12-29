"""The regulations a document can be checked against, and where their text comes from."""

REGULATIONS = {
    "udaap":       {"label": "UDAAP",                  "description": "Unfair, Deceptive, or Abusive Acts or Practices"},
    "tila":        {"label": "TILA / Reg Z / CARD Act", "description": "Truth in Lending Act"},
    "ecoa":        {"label": "ECOA / Reg B",            "description": "Equal Credit Opportunity Act"},
    "fcra":        {"label": "FCRA / Reg V",            "description": "Fair Credit Reporting Act"},
    "bsa":         {"label": "BSA / AML / OFAC / CIP",  "description": "Bank Secrecy Act / Anti-Money Laundering"},
    "pci":         {"label": "PCI DSS",                 "description": "Payment Card Industry Data Security Standard"},
    "scra":        {"label": "SCRA",                    "description": "Servicemembers Civil Relief Act"},
    "collections": {"label": "Collections Conduct",     "description": "FDCPA / Collection Practices"},
    "sr117":       {"label": "SR 11-7",                 "description": "Model Risk Management"},
}

ECFR = "https://www.ecfr.gov/api/renderer/v1/content/enhanced/current"
USCODE = "https://www.govinfo.gov/content/pkg/USCODE-2024-title12/html/USCODE-2024-title12-chap53-subchapV-partC"

# One-click sources for the knowledge base: name -> (page, regulation).
#
# Each must return the text of the rule itself, not a page about it. Regulations come from the
# eCFR (the government's current edition of the Code of Federal Regulations, updated daily), by
# subpart where a whole part is larger than one document may be. Statutes come from the U.S. Code
# at govinfo.gov.
PRESETS = {
    "UDAAP: the prohibition (12 U.S.C. 5531)": (f"{USCODE}-sec5531.htm", "udaap"),
    "UDAAP: prohibited acts (12 U.S.C. 5536)": (f"{USCODE}-sec5536.htm", "udaap"),
    "CFPB UDAAP examination manual": (
        "https://files.consumerfinance.gov/f/documents/cfpb_unfair-deceptive-abusive-acts-practices-udaaps_procedures_2023-09.pdf",
        "udaap"),
    "Reg Z: general rules and definitions (Subpart A)": (f"{ECFR}/title-12?part=1026&subpart=A", "tila"),
    "Reg Z: open-end credit (Subpart B)": (f"{ECFR}/title-12?part=1026&subpart=B", "tila"),
    "Reg Z: credit card rules (Subpart G)": (f"{ECFR}/title-12?part=1026&subpart=G", "tila"),
    "Reg B: equal credit opportunity (Subpart A)": (f"{ECFR}/title-12?part=1002&subpart=A", "ecoa"),
    "Reg V: fair credit reporting": (f"{ECFR}/title-12?part=1022", "fcra"),
    "Reg F: debt collection": (f"{ECFR}/title-12?part=1006", "collections"),
    "CFPB guide to the SCRA": (
        "https://www.consumerfinance.gov/consumer-tools/educator-tools/servicemembers/the-servicemembers-civil-relief-act-scra/",
        "scra"),
    "Fed SR 26-2: model risk management": ("https://www.federalreserve.gov/supervisionreg/srletters/sr2602.htm", "sr117"),
}


def describe(reg_ids: list) -> str:
    return "\n".join(f"- {REGULATIONS[r]['label']}: {REGULATIONS[r]['description']}"
                     for r in reg_ids if r in REGULATIONS)
