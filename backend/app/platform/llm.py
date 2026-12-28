"""The one place the application talks to the AI model.

Every call asks for a reply in a fixed JSON shape, checks why the model stopped
before trusting the text, and records token use and cost. The model is only used
for language work; no number or legal limit in the product comes from here.
"""
import json
import logging
import time
from typing import Optional

import anthropic
from sqlalchemy import insert

from backend.app.platform.config import get_settings
from backend.app.platform.db import new_id, now, tx
from backend.app.platform.schema import llm_calls

log = logging.getLogger("complyline.llm")

# A reply that is not streamed has to finish inside the request timeout.
MAX_OUTPUT_TOKENS = 16000

# US dollars per million tokens (input, output), by model family. Used for the cost
# estimate in the usage log only; an unknown model is logged without a cost.
_PRICES = (
    ("claude-fable-5-2", 8.0, 40.0), ("claude-mythos-5-2", 8.0, 40.0),
    ("claude-fable-5", 10.0, 50.0), ("claude-mythos-5", 10.0, 50.0),
    ("claude-opus-5-5", 4.0, 20.0), ("claude-opus-5-6", 4.0, 20.0), ("claude-opus-5", 5.0, 25.0),
    ("claude-opus-4", 5.0, 25.0),
    ("claude-sonnet-5", 2.0, 10.0), ("claude-sonnet-4", 3.0, 15.0),
    ("claude-haiku-5", 0.10, 0.50), ("claude-haiku-4", 1.0, 5.0),
)


class LLMError(Exception):
    """The model could not give a usable answer. The message is safe to show to a user."""


def is_configured() -> bool:
    return bool(get_settings().anthropic_api_key)


def estimate_cost(model: str, input_tokens: int, output_tokens: int, cache_read: int = 0,
                  cache_write: int = 0) -> Optional[float]:
    for prefix, price_in, price_out in _PRICES:
        if model.startswith(prefix):
            total = (input_tokens * price_in + output_tokens * price_out
                     + cache_read * price_in * 0.1 + cache_write * price_in * 1.25)
            return round(total / 1_000_000, 6)
    return None


# Set when the model in use turns out not to accept a JSON schema; the calls then
# fall back to asking for JSON in the prompt alone.
_schema_unsupported: set = set()


def _reply_text(response) -> str:
    return "".join(block.text for block in response.content if getattr(block, "type", "") == "text")


def _parse_json(text: str) -> dict:
    clean = text.replace("```json", "").replace("```", "").strip()
    try:
        value = json.loads(clean)
    except ValueError as error:
        raise LLMError(f"The AI reply was not valid JSON ({error}).") from error
    if not isinstance(value, dict):
        raise LLMError("The AI reply was not in the expected format.")
    return value


def _record(org_id, purpose, model, status, started, response=None, error="") -> None:
    usage = getattr(response, "usage", None)
    counts = {name: int(getattr(usage, name, 0) or 0) for name in
              ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")}
    cost = estimate_cost(model, counts["input_tokens"], counts["output_tokens"],
                         counts["cache_read_input_tokens"], counts["cache_creation_input_tokens"])
    duration_ms = int((time.monotonic() - started) * 1000)
    request_id = str(getattr(response, "_request_id", "") or "")
    stop_reason = str(getattr(response, "stop_reason", "") or "")
    log.info("llm call", extra={
        "purpose": purpose, "model": model, "status": status, "stop_reason": stop_reason,
        "input_tokens": counts["input_tokens"], "output_tokens": counts["output_tokens"],
        "cost_usd": cost, "duration_ms": duration_ms, "request_id": request_id, "error": error[:300]})
    try:
        with tx() as conn:
            conn.execute(insert(llm_calls).values(
                id=new_id(), org_id=org_id, purpose=purpose, model=model, status=status, stop_reason=stop_reason,
                input_tokens=counts["input_tokens"], output_tokens=counts["output_tokens"],
                cache_read_tokens=counts["cache_read_input_tokens"],
                cache_write_tokens=counts["cache_creation_input_tokens"], cost_usd=cost,
                duration_ms=duration_ms, request_id=request_id[:100], error=error[:2000], created_at=now()))
    except Exception:   # the usage log must never fail the call it describes
        log.exception("could not record llm usage")


def complete_json(*, purpose: str, system: str, user: str, schema: dict, max_tokens: Optional[int] = None,
                  org_id: Optional[str] = None) -> dict:
    """Ask the model for a reply matching `schema` and return it as a dict.

    Raises LLMError with a readable reason when there is no usable reply: the key is
    missing or refused, the service is unavailable, the reply was cut off, or it
    does not parse.
    """
    settings = get_settings()
    if not settings.anthropic_api_key:
        raise LLMError("Server is not configured with an ANTHROPIC_API_KEY.")
    model = settings.model
    limit = min(max_tokens or settings.max_tokens, MAX_OUTPUT_TOKENS)
    # The SDK retries rate limits, overload and dropped connections itself.
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key, timeout=settings.llm_timeout_seconds,
                                 max_retries=2)
    request = dict(model=model, max_tokens=limit, system=system,
                   messages=[{"role": "user", "content": user}])

    def send(with_schema: bool):
        if with_schema:
            return client.messages.create(
                **request, output_config={"format": {"type": "json_schema", "schema": schema}})
        return client.messages.create(**request)

    started = time.monotonic()
    response = None
    try:
        use_schema = model not in _schema_unsupported
        for attempt in (1, 2):
            try:
                response = send(use_schema)
            except anthropic.BadRequestError as error:
                # An older model may not accept a JSON schema: ask in the prompt alone instead.
                if use_schema and any(word in str(error).lower() for word in ("output_config", "schema", "format")):
                    log.warning("model %s refused the JSON schema, continuing without it: %s", model, error)
                    _schema_unsupported.add(model)
                    use_schema = False
                    response = send(False)
                else:
                    raise
            if getattr(response, "stop_reason", "") == "schema_enforcement_failed" and attempt == 1:
                continue    # resending can succeed
            break
    except anthropic.AuthenticationError as error:
        _record(org_id, purpose, model, "error", started, error=str(error))
        raise LLMError("The AI service rejected the server's API key.") from error
    except anthropic.PermissionDeniedError as error:
        _record(org_id, purpose, model, "error", started, error=str(error))
        raise LLMError("The server's API key is not allowed to use this AI model.") from error
    except anthropic.NotFoundError as error:
        _record(org_id, purpose, model, "error", started, error=str(error))
        raise LLMError(f"The AI model {model!r} is not available.") from error
    except anthropic.RateLimitError as error:
        _record(org_id, purpose, model, "error", started, error=str(error))
        raise LLMError("The AI service is rate limiting requests. Try again in a few minutes.") from error
    except anthropic.APIStatusError as error:
        _record(org_id, purpose, model, "error", started, error=str(error))
        raise LLMError(f"The AI service returned an error ({error.status_code}).") from error
    except anthropic.APIConnectionError as error:
        _record(org_id, purpose, model, "error", started, error=str(error))
        raise LLMError("The AI service could not be reached.") from error
    except Exception as error:
        log.exception("unexpected error calling the model")
        _record(org_id, purpose, model, "error", started, error=f"{type(error).__name__}: {error}")
        raise LLMError("The AI analysis failed unexpectedly. The error has been logged.") from error

    stop_reason = getattr(response, "stop_reason", "") or ""
    problem = None
    if stop_reason == "max_tokens":
        problem = (f"The AI reply was cut off at the {limit}-token limit before it was complete. "
                   "Check fewer regulations at once, or raise MAX_TOKENS.")
    elif stop_reason == "refusal":
        problem = "The AI model declined to analyse this document."
    elif stop_reason == "schema_enforcement_failed":
        problem = "The AI reply did not match the expected format."
    if problem:
        _record(org_id, purpose, model, "error", started, response, problem)
        raise LLMError(problem)
    try:
        result = _parse_json(_reply_text(response))
    except LLMError as error:
        _record(org_id, purpose, model, "error", started, response, str(error))
        raise
    _record(org_id, purpose, model, "ok", started, response)
    return result
