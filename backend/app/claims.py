"""Second AI pass with evidence grounding.

The model lists every claim with the website passage that supports it.
Code then confirms the passage really exists, so support cannot be invented.
"""
import json
import re
import unicodedata

from pydantic import Field

from .llm.manager import AllProvidersFailed
from .schemas import Strict

UNCHECKED = "Not fact-checked (no provider available). Review the text yourself."
NO_CLAIMS = "The checker listed no claims for this concept. Review the text yourself."


class Claim(Strict):
    variant: int = Field(ge=1, le=3)
    claim: str = Field(min_length=1, max_length=220)
    quote: str = Field(max_length=600)
    supported: bool
    reason: str = Field(max_length=220)


class ClaimReport(Strict):
    claims: list[Claim] = Field(max_length=30)


def normalize(text: str) -> str:
    """Ignore differences in case, spacing, dash and quote characters."""
    text = unicodedata.normalize("NFKC", text).lower().replace("\\", "")
    text = re.sub(r"[\u2010-\u2015]", "-", text)
    text = text.translate(str.maketrans("\u2018\u2019\u201c\u201d", "''\"\""))
    return " ".join(text.split()).strip(" .\"'")


async def check_claims(variants: list[dict], evidence: str, generate_json) -> list[list[str]]:
    copy = [
        {"variant": i, **{k: v[k] for k in ("headline", "body", "cta", "incentive")}}
        for i, v in enumerate(variants, 1)
    ]
    prompt = f"""You are a strict fact checker for marketing copy.
Headlines and slogans are claims too: check each headline first.
List EVERY factual claim in every popup, including true ones. Make one entry per
single fact: split lists such as "clean, vegan and pet-friendly" into three claims.
For each claim:
- quote: copy, character for character, the shortest website passage that proves it,
  or "" if there is none. Never paraphrase the quote.
- supported: true only if the quote proves the whole claim at the same strength.
  "zero plastic footprint" does not prove "zero plastic packaging". Items from
  different products do not prove they are in one product.
- reason: if not supported, say why in a few words, otherwise "".

Website evidence: {evidence}

Popups: {json.dumps(copy, ensure_ascii=False)}"""

    try:
        report = await generate_json("Claim Check", prompt, ClaimReport, max_tokens=1800)
    except AllProvidersFailed:
        return [[UNCHECKED] for _ in variants]

    source = normalize(evidence)
    warnings = [[] for _ in variants]
    for item in report["claims"]:
        quote = normalize(item["quote"])
        if not quote or quote not in source:
            problem = "no matching text found on the website."
        elif not item["supported"]:
            problem = item["reason"] or "the website text does not fully support this."
        else:
            continue
        warnings[item["variant"] - 1].append(f"“{item['claim']}”: {problem}")

    listed = {item["variant"] for item in report["claims"]}
    for index, found in enumerate(warnings, 1):
        if index not in listed:
            found.append(NO_CLAIMS)
    return warnings