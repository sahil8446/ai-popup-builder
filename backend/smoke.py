"""Live check of one provider:  python smoke.py groq   (or gemini, openai)"""
import asyncio
import sys

from app.config import settings
from app.llm.manager import generate_json
from app.main import logger  # noqa: F401  (turns on logging)
from app.schemas import BrandAnalysis, PopupSet

settings.ai_provider, settings.fallback_providers = sys.argv[1], ""
TEXT = "Acme Roasters sells single-origin coffee beans to home brewers."


async def go():
    print(await generate_json("Brand Analysis", TEXT, BrandAnalysis, 1024))
    print(await generate_json("Popup Generation", f"Create 3 different email popup concepts, "
                              f"short text, empty incentive. {TEXT}", PopupSet, 2500))

asyncio.run(go())