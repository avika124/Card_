"""The cards whose public pages are read every day.

The list lives in the database so an administrator can add a competitor without a code
change. The built-in list below is added on first use and whenever a new built-in card
ships; a card an administrator has switched off stays off.
"""
from __future__ import annotations

import re
from typing import Optional

from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError

from backend.app.platform.db import all_rows, now, one_row, tx
from backend.app.platform.http import check_url
from backend.app.platform.schema import market_sources

TIERS = ("no_fee", "mid_fee", "premium", "super_premium")

# (key, issuer, card name, tier, marketing page, rates-and-fees page or "" to follow the link on the marketing page)
BUILTIN = [
    ("chase_freedom_unlimited", "Chase", "Chase Freedom Unlimited", "no_fee",
     "https://creditcards.chase.com/cash-back-credit-cards/freedom/unlimited", ""),
    ("citi_double_cash", "Citi", "Citi Double Cash", "no_fee",
     "https://www.citi.com/credit-cards/citi-double-cash-credit-card", ""),
    ("wells_fargo_active_cash", "Wells Fargo", "Wells Fargo Active Cash", "no_fee",
     "https://creditcards.wellsfargo.com/active-cash-credit-card/", ""),
    ("discover_it_cash_back", "Discover", "Discover it Cash Back", "no_fee",
     "https://www.discover.com/credit-cards/cash-back/it-card.html", ""),
    ("capital_one_quicksilver", "Capital One", "Capital One Quicksilver", "no_fee",
     "https://www.capitalone.com/credit-cards/quicksilver/", ""),
    ("wells_fargo_autograph", "Wells Fargo", "Wells Fargo Autograph", "no_fee",
     "https://creditcards.wellsfargo.com/autograph-visa-credit-card/", ""),
    ("truist_enjoy_cash", "Truist", "Truist Enjoy Cash", "no_fee",
     "https://www.truist.com/credit-cards/enjoy-cash", ""),
    ("td_double_up", "TD Bank", "TD Double Up", "no_fee",
     "https://www.td.com/us/en/personal-banking/credit-cards/double-up",
     "https://www.td.com/content/dam/tdb/document/pdf/personal-banking/tddoubleup-personal-terms-en.pdf"),
    ("navy_federal_cash_rewards", "Navy Federal", "Navy Federal cashRewards", "no_fee",
     "https://www.navyfederal.org/loans-cards/credit-cards/cash-rewards/",
     "https://www.navyfederal.org/content/dam/nfculibs/pdfs/credit-debit-cards/nfcu_573cash.pdf"),
    ("chase_sapphire_preferred", "Chase", "Chase Sapphire Preferred", "mid_fee",
     "https://creditcards.chase.com/rewards-credit-cards/sapphire/preferred", ""),
    ("capital_one_venture", "Capital One", "Capital One Venture", "mid_fee",
     "https://www.capitalone.com/credit-cards/venture/", ""),
    ("wells_fargo_autograph_journey", "Wells Fargo", "Wells Fargo Autograph Journey", "mid_fee",
     "https://creditcards.wellsfargo.com/autograph-journey-visa-credit-card/", ""),
    ("capital_one_venture_x", "Capital One", "Capital One Venture X", "premium",
     "https://www.capitalone.com/credit-cards/venture-x/", ""),
    ("amex_gold", "American Express", "Amex Gold", "premium",
     "https://www.americanexpress.com/us/credit-cards/card/gold-card/", ""),
    ("chase_united_quest", "Chase", "Chase United Quest", "premium",
     "https://creditcards.chase.com/travel-credit-cards/united/united-quest", ""),
    ("chase_sapphire_reserve", "Chase", "Chase Sapphire Reserve", "super_premium",
     "https://creditcards.chase.com/rewards-credit-cards/sapphire/reserve", ""),
    ("amex_platinum", "American Express", "Amex Platinum", "super_premium",
     "https://www.americanexpress.com/us/credit-cards/card/platinum/", ""),
    ("chase_united_club", "Chase", "Chase United Club", "super_premium",
     "https://creditcards.chase.com/travel-credit-cards/united/club-infinite", ""),
]


class SourceError(ValueError):
    """The card cannot be added as given; the message is shown to the administrator."""


def seed() -> None:
    """Add the built-in cards that are not in the list yet."""
    with tx() as conn:
        have = set(conn.execute(select(market_sources.c.card_key)).scalars())
    for position, (key, issuer, name, tier, marketing, terms) in enumerate(BUILTIN):
        if key in have:
            continue
        try:
            with tx() as conn:
                conn.execute(insert(market_sources).values(
                    card_key=key, issuer=issuer, card_name=name, tier=tier, marketing_url=marketing, terms_url=terms,
                    is_active=True, is_builtin=True, position=position, created_at=now(), updated_at=now()))
        except IntegrityError:      # another process added it at the same moment
            pass


def list_sources(active_only: bool = False) -> list:
    seed()
    query = select(market_sources).order_by(market_sources.c.position, market_sources.c.card_name)
    if active_only:
        query = query.where(market_sources.c.is_active.is_(True))
    with tx() as conn:
        return all_rows(conn.execute(query))


def get_source(card_key: str) -> Optional[dict]:
    with tx() as conn:
        return one_row(conn.execute(select(market_sources).where(market_sources.c.card_key == card_key)))


def _public_url(url: str, what: str) -> str:
    try:
        return check_url((url or "").strip())
    except Exception as error:
        raise SourceError(f"The {what} must be a public https address ({getattr(error, 'message', error)}).") from None


def add_source(issuer: str, card_name: str, tier: str, marketing_url: str, terms_url: str = "") -> dict:
    issuer, card_name = (issuer or "").strip(), (card_name or "").strip()
    if not issuer or not card_name:
        raise SourceError("Give the issuer and the name of the card.")
    if tier not in TIERS:
        raise SourceError("Choose one of the four card tiers.")
    marketing_url = _public_url(marketing_url, "card's page")
    terms_url = _public_url(terms_url, "rates and fees page") if (terms_url or "").strip() else ""
    key = re.sub(r"[^a-z0-9]+", "_", f"{issuer} {card_name}".lower()).strip("_")[:64]
    if not key:
        raise SourceError("Give the issuer and the name of the card.")
    with tx() as conn:
        taken = conn.execute(select(market_sources.c.card_key).where(
            (market_sources.c.card_key == key) | (market_sources.c.marketing_url == marketing_url))).first()
        if taken:
            raise SourceError("That card is already in the list.")
        position = len(list(conn.execute(select(market_sources.c.card_key))))
        conn.execute(insert(market_sources).values(
            card_key=key, issuer=issuer[:100], card_name=card_name[:200], tier=tier, marketing_url=marketing_url,
            terms_url=terms_url, is_active=True, is_builtin=False, position=position,
            created_at=now(), updated_at=now()))
    return get_source(key)


def set_active(card_key: str, active: bool) -> Optional[dict]:
    with tx() as conn:
        changed = conn.execute(update(market_sources).where(market_sources.c.card_key == card_key)
                               .values(is_active=active, updated_at=now()))
    return get_source(card_key) if changed.rowcount else None
