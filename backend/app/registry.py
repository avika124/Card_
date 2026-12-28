"""Importing this module registers every background job handler."""
from backend.app.compliance import jobs as _compliance_jobs  # noqa: F401
from backend.app.market import jobs as _market_jobs  # noqa: F401
from backend.app.regulations import jobs as _regulations_jobs  # noqa: F401
