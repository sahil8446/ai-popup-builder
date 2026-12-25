import json
import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .claims import check_claims
from .config import settings
from .limits import rate_limit
from .llm.manager import AllProvidersFailed, generate_json
from .popups import router as popups_router
from .schemas import BrandAnalysis, BrandContext, GenerateRequest, GenerateResponse, PopupSet
from .website import WebsiteFetchError, analyze_website

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

PROMPT_CHARS = 4000  # keeps both calls within a small tokens-per-minute limit

app = FastAPI(title="AI Popup Builder API", version="0.3.0")
app.middleware("http")(rate_limit)  # added first, so CORS wraps it
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-Owner-Key", "Authorization"],
)
app.include_router(popups_router)

GOALS = {
    "newsletter": "Invite signups for updates or tips. Do not lead with an offer.",
    "discount": "Feature only an offer shown in the evidence, with exact price and code.",
    "lead_magnet": "Ask for an email for useful information. Never invent a guide or gift.",
}

@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/api/generate", response_model=GenerateResponse)
async def generate_popups(payload: GenerateRequest):
    try:
        site = await analyze_website(str(payload.website_url))
        evidence = json.dumps(
            {**site, "page_text": site["page_text"][:PROMPT_CHARS]}, ensure_ascii=False
        )

        brand = await generate_json(
            "Brand Analysis",
            "Using only this website evidence, without inventing facts, give a concise "
            "brand summary, likely audience, communication tone and value proposition. "
            f"Keep tone under 80 characters and the others under 250.\n\n{evidence}",
            BrandAnalysis,
            max_tokens=1024,
        )

        popups = await generate_json(
            "Popup Generation",
            f"""Create exactly 3 meaningfully different email capture popup concepts.

Website evidence: {evidence}
Brand analysis: {json.dumps(brand, ensure_ascii=False)}
Goal: {GOALS[payload.goal]}
Audience hint: {payload.audience or 'infer cautiously from the evidence'}

Maximum characters including spaces: name 50, headline 80, body 220, cta 32,
incentive 100, rationale 250, tone 30. Aim well under each limit.
Never invent discounts, free items or guarantees. If the evidence shows no
incentive, incentive must be "". Headlines must not be deceptive.
Copy claims exactly as the evidence words them. Do not strengthen or merge them.
Never combine ingredients or benefits from different products into one product.
The CTA is an email signup button: it must not promise a product or purchase.""",
            PopupSet,
            max_tokens=2500,
            context={"evidence": evidence},
        )

        warnings = await check_claims(popups["variants"], evidence, generate_json, site["page_text"])

        return GenerateResponse(
            brand=BrandContext(
                website_url=str(payload.website_url),
                title=site["title"],
                description=site["description"],
                page_text=site["page_text"][:1600],
                brand_summary=brand["brand_summary"],
            ),
            variants=[{**v, "warnings": w} for v, w in zip(popups["variants"], warnings)],
        )
    except WebsiteFetchError as exc:
        raise HTTPException(400, str(exc)) from exc
    except AllProvidersFailed as exc:
        raise HTTPException(502, str(exc)) from exc
    except Exception as exc:
        logger.exception("Unexpected error")
        raise HTTPException(500, "Unexpected server error.") from exc