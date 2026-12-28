"""Every table in one place, so the migrations and the code agree on the schema.

Each record that belongs to a customer carries org_id, and every query filters on it.
"""
from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Column,
    Float,
    ForeignKey,
    Index,
    Integer,
    Table,
    UniqueConstraint,
    text,
)

from backend.app.platform.db import CleanString as String
from backend.app.platform.db import CleanText as Text
from backend.app.platform.db import UTCDateTime, metadata

_BIG_ID = BigInteger().with_variant(Integer, "sqlite")


def _id():
    return Column("id", String(64), primary_key=True)


def _org(nullable=False):
    return Column("org_id", String(64), ForeignKey("organisations.id"), nullable=nullable, index=True)


organisations = Table(
    "organisations", metadata,
    _id(),
    Column("name", String(200), nullable=False, unique=True),
    Column("created_at", UTCDateTime, nullable=False),
)

users = Table(
    "users", metadata,
    _id(), _org(),
    Column("email", String(320), nullable=False, unique=True),
    Column("name", String(200), nullable=False),
    Column("role", String(32), nullable=False, server_default="submitter"),
    Column("department", String(200), nullable=False, server_default=""),
    Column("password_hash", Text, nullable=False),
    Column("salt", String(128), nullable=False, server_default=""),
    Column("created_at", UTCDateTime, nullable=False),
    Column("last_login", UTCDateTime),
    Column("is_active", Boolean, nullable=False, server_default=text("true")),
    Column("must_change_password", Boolean, nullable=False, server_default=text("false")),
    Column("token_version", Integer, nullable=False, server_default="0"),
)

login_attempts = Table(
    "login_attempts", metadata,
    Column("id", _BIG_ID, primary_key=True, autoincrement=True),
    Column("email", String(320), nullable=False),
    Column("ip_address", String(64), nullable=False, server_default=""),
    Column("succeeded", Boolean, nullable=False, server_default=text("false")),
    Column("attempted_at", UTCDateTime, nullable=False),
    Index("ix_login_attempts_email_attempted_at", "email", "attempted_at"),
    Index("ix_login_attempts_ip_address_attempted_at", "ip_address", "attempted_at"),
)

submissions = Table(
    "submissions", metadata,
    _id(), _org(),
    Column("title", String(300), nullable=False),
    Column("document_text", Text, nullable=False),
    Column("document_name", String(300), nullable=False, server_default=""),
    Column("doc_type", String(64), nullable=False, server_default="marketing"),
    Column("product", String(200), nullable=False, server_default="general"),
    Column("channel", String(64), nullable=False, server_default="general"),
    Column("submitted_by", String(64), ForeignKey("users.id"), nullable=False),
    Column("status", String(32), nullable=False, server_default="pending", index=True),
    Column("priority", String(32), nullable=False, server_default="normal"),
    Column("regulations", JSON, nullable=False),
    Column("run_conflict", Boolean, nullable=False, server_default=text("true")),
    Column("submitted_at", UTCDateTime, nullable=False),
    Column("reviewed_at", UTCDateTime),
    Column("reviewed_by", String(64)),
    Column("analysis_error", Text, nullable=False, server_default=""),
)

findings = Table(
    "findings", metadata,
    _id(),
    Column("submission_id", String(64), ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("position", Integer, nullable=False, server_default="0"),
    Column("regulation", String(200), nullable=False),
    Column("severity", String(16), nullable=False),
    Column("issue", Text, nullable=False),
    Column("detail", Text, nullable=False),
    Column("regulatory_citation", Text, nullable=False, server_default=""),
    Column("excerpt", Text, nullable=False, server_default=""),
    Column("recommendation", Text, nullable=False, server_default=""),
    Column("is_false_positive", Boolean, nullable=False, server_default=text("false")),
    Column("reviewed_by", String(64)),
    Column("reviewed_at", UTCDateTime),
)

conflicts = Table(
    "conflicts", metadata,
    _id(),
    Column("submission_id", String(64), ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("position", Integer, nullable=False, server_default="0"),
    Column("severity", String(16), nullable=False),
    Column("category", String(64), nullable=False),
    Column("title", Text, nullable=False),
    Column("new_doc_says", Text, nullable=False),
    Column("prior_says", Text, nullable=False),
    Column("prior_source", Text, nullable=False),
    Column("explanation", Text, nullable=False),
    Column("recommendation", Text, nullable=False),
    Column("is_false_positive", Boolean, nullable=False, server_default=text("false")),
)

reviews = Table(
    "reviews", metadata,
    _id(),
    Column("submission_id", String(64), ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("reviewer_id", String(64), ForeignKey("users.id"), nullable=False),
    Column("decision", String(32), nullable=False),
    Column("notes", Text, nullable=False, server_default=""),
    Column("reviewed_at", UTCDateTime, nullable=False),
)

# Append-only: the application only ever inserts here, and on Postgres a trigger
# refuses updates and deletes.
audit_log = Table(
    "audit_log", metadata,
    _id(), _org(nullable=True),
    Column("user_id", String(64)),
    Column("user_email", String(320)),
    Column("action", String(64), nullable=False),
    Column("entity_type", String(64), nullable=False, server_default=""),
    Column("entity_id", String(200), nullable=False, server_default=""),
    Column("detail", Text, nullable=False, server_default=""),
    Column("ip_address", String(64), nullable=False, server_default=""),
    Column("timestamp", UTCDateTime, nullable=False, index=True),
)

notifications = Table(
    "notifications", metadata,
    _id(), _org(),
    Column("user_id", String(64), ForeignKey("users.id"), nullable=False),
    Column("type", String(64), nullable=False),
    Column("title", Text, nullable=False),
    Column("message", Text, nullable=False),
    Column("link", Text, nullable=False, server_default=""),
    Column("is_read", Boolean, nullable=False, server_default=text("false")),
    Column("created_at", UTCDateTime, nullable=False),
    Index("ix_notifications_user_id_is_read", "user_id", "is_read"),
)

reg_watches = Table(
    "reg_watches", metadata,
    _id(), _org(),
    Column("regulation", String(64), nullable=False),
    Column("source_url", Text, nullable=False),
    Column("source_name", String(200), nullable=False),
    Column("last_content_hash", String(128), nullable=False, server_default=""),
    Column("last_checked", UTCDateTime),
    Column("created_by", String(64), nullable=False),
    Column("is_active", Boolean, nullable=False, server_default=text("true")),
    Column("created_at", UTCDateTime, nullable=False),
)

# Reference text the analysis searches: regulations (library "regulations") and the
# organisation's own earlier communications (library "memory").
library_chunks = Table(
    "library_chunks", metadata,
    Column("id", _BIG_ID, primary_key=True, autoincrement=True),
    _org(),
    Column("library", String(32), nullable=False),
    Column("collection", String(64), nullable=False),
    Column("chunk_key", String(400), nullable=False),
    Column("source", String(300), nullable=False),
    Column("text", Text, nullable=False),
    Column("chunk_idx", Integer, nullable=False, server_default="0"),
    Column("regulation", String(64), nullable=False, server_default=""),
    Column("product", String(200), nullable=False, server_default=""),
    Column("doc_type", String(64), nullable=False, server_default=""),
    Column("doc_date", String(32), nullable=False, server_default=""),
    Column("version", String(64), nullable=False, server_default=""),
    Column("tags", Text, nullable=False, server_default=""),
    Column("section", Text, nullable=False, server_default=""),
    Column("url", Text, nullable=False, server_default=""),
    Column("created_at", UTCDateTime, nullable=False),
    UniqueConstraint("org_id", "library", "collection", "chunk_key"),
    Index("ix_library_chunks_org_id_library_collection", "org_id", "library", "collection"),
)

# Public competitor pricing; the same for every organisation. Every observation is kept.
market_pricing = Table(
    "market_pricing", metadata,
    _id(),
    Column("run_id", String(64), nullable=False),
    Column("card_key", String(64), nullable=False),
    Column("issuer", String(100), nullable=False),
    Column("card_name", String(200), nullable=False),
    Column("tier", String(32), nullable=False),
    Column("source_url", Text, nullable=False),
    Column("fetched_at", UTCDateTime, nullable=False),
    Column("status", String(16), nullable=False),
    Column("error", Text, nullable=False, server_default=""),
    Column("purchase_apr_low", Float),
    Column("purchase_apr_high", Float),
    Column("annual_fee", Float),
    Column("base_rewards_rate", Float),
    Column("evidence", JSON, nullable=False),
    Index("ix_market_pricing_card_key_fetched_at", "card_key", "fetched_at"),
)

jobs = Table(
    "jobs", metadata,
    _id(), _org(nullable=True),
    Column("kind", String(64), nullable=False),
    Column("payload", JSON, nullable=False),
    Column("status", String(16), nullable=False, server_default="queued"),   # queued | running | succeeded | failed
    Column("dedupe_key", String(200)),
    Column("attempts", Integer, nullable=False, server_default="0"),
    Column("max_attempts", Integer, nullable=False, server_default="3"),
    Column("timeout_seconds", Integer, nullable=False, server_default="900"),
    Column("run_after", UTCDateTime, nullable=False),
    Column("locked_by", String(100)),
    Column("locked_at", UTCDateTime),
    Column("last_error", Text, nullable=False, server_default=""),
    Column("result", JSON),
    Column("created_at", UTCDateTime, nullable=False),
    Column("started_at", UTCDateTime),
    Column("finished_at", UTCDateTime),
    Index("ix_jobs_status_run_after", "status", "run_after"),
    # At most one waiting or running job per dedupe key.
    Index("uq_jobs_active_dedupe_key", "dedupe_key", unique=True,
          postgresql_where=text("status IN ('queued', 'running') AND dedupe_key IS NOT NULL"),
          sqlite_where=text("status IN ('queued', 'running') AND dedupe_key IS NOT NULL")),
)

schedules = Table(
    "schedules", metadata,
    Column("name", String(64), primary_key=True),
    Column("kind", String(64), nullable=False),
    Column("payload", JSON, nullable=False),
    Column("interval_seconds", Integer, nullable=False),
    Column("next_run_at", UTCDateTime, nullable=False),
    Column("last_run_at", UTCDateTime),
    Column("enabled", Boolean, nullable=False, server_default=text("true")),
)

worker_heartbeats = Table(
    "worker_heartbeats", metadata,
    Column("worker_id", String(100), primary_key=True),
    Column("kind", String(16), nullable=False),          # worker | embedded
    Column("started_at", UTCDateTime, nullable=False),
    Column("last_seen_at", UTCDateTime, nullable=False),
)

llm_calls = Table(
    "llm_calls", metadata,
    _id(), _org(nullable=True),
    Column("purpose", String(64), nullable=False),
    Column("model", String(100), nullable=False),
    Column("status", String(16), nullable=False),         # ok | error
    Column("stop_reason", String(64), nullable=False, server_default=""),
    Column("input_tokens", Integer, nullable=False, server_default="0"),
    Column("output_tokens", Integer, nullable=False, server_default="0"),
    Column("cache_read_tokens", Integer, nullable=False, server_default="0"),
    Column("cache_write_tokens", Integer, nullable=False, server_default="0"),
    Column("cost_usd", Float),
    Column("duration_ms", Integer, nullable=False, server_default="0"),
    Column("request_id", String(100), nullable=False, server_default=""),
    Column("error", Text, nullable=False, server_default=""),
    Column("created_at", UTCDateTime, nullable=False, index=True),
)

app_meta = Table(
    "app_meta", metadata,
    Column("key", String(100), primary_key=True),
    Column("value", Text, nullable=False),
    Column("updated_at", UTCDateTime, nullable=False),
)
