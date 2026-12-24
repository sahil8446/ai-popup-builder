import asyncio
import logging
import time

from pydantic import ValidationError

from ..config import settings
from .providers import PROVIDERS, TIMEOUT, provider_schema

logger = logging.getLogger(__name__)

COOLDOWN = 600  # seconds to skip a provider after a quota or auth failure
MAX_WAIT = 10   # longest rate-limit wait before falling back instead
_blocked: dict[str, tuple[float, str]] = {}


class AllProvidersFailed(RuntimeError):
    pass


def classify(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return "invalid_output"
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    text = str(exc).lower()
    if "insufficient_quota" in text or "credit_balance_exhausted" in text:
        return "quota_exhausted"
    if status in (401, 403) or "api_key_invalid" in text:
        return "authentication"
    if status == 429:
        return "rate_limit"
    if "json_validate_failed" in text:
        return "invalid_output"
    if status == 404:
        return "model_not_found"
    if status in (400, 413, 422):
        return "invalid_request"
    if isinstance(status, int) and status >= 500:
        return "unavailable"
    if isinstance(exc, TimeoutError) or "timeout" in type(exc).__name__.lower():
        return "timeout"
    if "connect" in type(exc).__name__.lower():
        return "network"
    return "unknown"


def retry_delay(category: str, exc: Exception) -> float | None:
    """Seconds to wait before one retry, or None to move to the next provider."""
    if category in ("invalid_output", "unavailable", "network"):
        return 1
    if category == "rate_limit":
        headers = getattr(getattr(exc, "response", None), "headers", {})
        try:
            wait = float(headers.get("retry-after", ""))
        except ValueError:
            return None
        return wait if wait <= MAX_WAIT else None
    return None


async def generate_json(operation, prompt, model, max_tokens, context=None) -> dict:
    order = [settings.ai_provider, *settings.fallback_providers.split(",")]
    order = list(dict.fromkeys(p.strip().lower() for p in order if p.strip()))
    schema = provider_schema(model)
    failures = []

    for name in order:
        call = PROVIDERS.get(name)
        if call is None or not getattr(settings, f"{name}_api_key", ""):
            failures.append(f"{name}: not configured")
            continue
        until, reason = _blocked.get(name, (0, ""))
        if time.monotonic() < until:
            failures.append(f"{name}: {reason} (skipped)")
            continue

        for attempt in (1, 2):
            logger.info("[%s] Trying %s (attempt %d)", operation, name, attempt)
            try:
                text = await asyncio.wait_for(call(prompt, schema, max_tokens), TIMEOUT + 5)
                result = model.model_validate_json(text or "", context=context)
                logger.info("[%s] Completed with %s", operation, name)
                return result.model_dump()
            except Exception as exc:
                category = classify(exc)
                # Log types and codes only: messages can echo keys or page text.
                detail = (
                    [(e["loc"], e["type"]) for e in exc.errors()]
                    if isinstance(exc, ValidationError)
                    else type(exc).__name__
                )
                logger.warning("[%s] %s failed: %s %s", operation, name, category, detail)
                if category in ("quota_exhausted", "authentication"):
                    _blocked[name] = (time.monotonic() + COOLDOWN, category)
                delay = retry_delay(category, exc)
                if delay is None or attempt == 2:
                    failures.append(f"{name}: {category}")
                    break
                await asyncio.sleep(delay)

    raise AllProvidersFailed(f"{operation} failed. " + "; ".join(failures))