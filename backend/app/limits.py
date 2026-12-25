"""In-memory rate limits. Enough for one server instance."""
import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse

WINDOW = 600  # seconds
_hits: dict[str, deque] = defaultdict(deque)


def allow(key: str, limit: int, window: int = WINDOW) -> bool:
    now = time.monotonic()
    hits = _hits[key]
    while hits and now - hits[0] > window:
        hits.popleft()
    if len(hits) >= limit:
        return False
    hits.append(now)
    return True


async def rate_limit(request: Request, call_next):
    if request.method == "POST":
        ip = request.client.host if request.client else "unknown"
        if request.url.path == "/api/generate":
            # The global cap protects LLM quota even if callers change IPs.
            ok = allow(f"gen:{ip}", 5) and allow("gen:all", 30, 3600)
        elif request.url.path.startswith("/api/auth/"):
            ok = allow(f"auth:{ip}", 10)  # slows password guessing
        elif request.url.path.endswith("/events"):
            ok = allow(f"event:{ip}", 100)
        else:
            ok = allow(f"post:{ip}", 30)
        if not ok:
            return JSONResponse({"detail": "Too many requests. Please try again later."}, 429)
    return await call_next(request)