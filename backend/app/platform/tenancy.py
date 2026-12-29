"""Which organisation the current piece of work belongs to.

Every query already filters on org_id. This is the second lock: once a request has
identified its user, or a background job its organisation, that organisation is bound
here, and on Postgres every transaction tells the database (see db.py). Row-level
security policies then hide every other organisation's rows, so a query that forgot
its filter returns nothing it should not.

What this does and does not protect against: it stops a mistake in this application from
showing one organisation another's data. It is not a defence against someone who holds the
database password, who can name any scope they like.

Work that belongs to no single organisation (sign-in before the user is known, the
daily schedules, migrations) runs in the system scope and sees every row.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterator, Optional

SYSTEM = "*"
_org: ContextVar[Optional[str]] = ContextVar("complyline_org", default=None)


def bind(org_id: Optional[str]) -> None:
    """Bind the rest of this request (or thread) to one organisation."""
    _org.set(org_id or None)


def current() -> str:
    """The bound organisation's id, or SYSTEM when none is bound."""
    return _org.get() or SYSTEM


@contextmanager
def scoped(org_id: Optional[str]) -> Iterator[None]:
    """Run a block for one organisation; `None` runs it in the system scope."""
    token = _org.set(org_id or None)
    try:
        yield
    finally:
        _org.reset(token)
