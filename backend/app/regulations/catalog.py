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

# One-click sources for the knowledge base: name -> (page, regulation).
PRESETS = {
    "CFPB UDAAP": ("https://www.consumerfinance.gov/compliance/supervisory-guidance/unfair-deceptive-abusive-acts-or-practices-udaaps/", "udaap"),
    "Reg Z (TILA)": ("https://www.consumerfinance.gov/rules-policy/regulations/1026/", "tila"),
    "Reg B (ECOA)": ("https://www.consumerfinance.gov/rules-policy/regulations/1002/", "ecoa"),
    "Reg V (FCRA)": ("https://www.consumerfinance.gov/rules-policy/regulations/1022/", "fcra"),
    "Reg F (FDCPA)": ("https://www.consumerfinance.gov/rules-policy/regulations/1006/", "collections"),
    "SCRA Guide": ("https://www.consumerfinance.gov/consumer-tools/military-financial-relief/", "scra"),
    "Fed SR 11-7": ("https://www.federalreserve.gov/supervisionreg/srletters/sr1107.htm", "sr117"),
}


def describe(reg_ids: list) -> str:
    return "\n".join(f"- {REGULATIONS[r]['label']}: {REGULATIONS[r]['description']}"
                     for r in reg_ids if r in REGULATIONS)
