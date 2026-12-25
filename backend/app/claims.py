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


# Wording that must appear on the website before a popup may use it.
RISKY = ("zero waste", "proven", "guaranteed", "certified", "all in one",
         "one bottle", "single bottle", "pet friendly", "#1")
# Words that narrow a claim: "plastic footprint" must not shrink to "plastic".
QUALIFIERS = ("footprint",)
COPY_FIELDS = ("headline", "body", "cta", "incentive")


class Claim(Strict):
    variant: int = Field(ge=1, le=3)
    claim: str = Field(min_length=1, max_length=220)
    quote: str = Field(max_length=600)
    supported: bool
    reason: str = Field(max_length=220)


class ClaimReport(Strict):
    claims: list[Claim] = Field(max_length=30)


def normalize(text: str) -> str:
    """Compare words only: ignore case, spacing and punctuation."""
    text = unicodedata.normalize("NFKC", text).lower()
    return " ".join(re.sub(r"[^\w%]+", " ", text).split())


def on_site(claim: str, source: str) -> bool:
    """True if the website uses this exact wording (three words or more)."""
    words = normalize(claim)
    return len(words.split()) >= 3 and f" {words} " in f" {source} "


def rule_warnings(variant: dict, website: str) -> list[str]:
    """Checks that need no model, so they behave the same on every run."""
    copy = f" {normalize(' '.join(variant[field] for field in COPY_FIELDS))} "
    source = normalize(website)
    source = source.replace("single bottle", "one bottle")
    copy = copy.replace("single bottle", "one bottle")
    found = [
        f"“{phrase}” does not appear on the website."
        for phrase in RISKY
        if f" {normalize(phrase)} " in copy and f" {normalize(phrase)} " not in f" {source} "
    ]
    words = source.split()
    stems = {
        (f"{words[i - 2]} {words[i - 1]}", word)
        for i, word in enumerate(words)
        if i >= 2 and word in QUALIFIERS
    }
    found += [
        f"The website says “{stem} {word}”; the popup drops “{word}”."
        for stem, word in sorted(stems)
        if f" {stem} " in copy and f" {stem} {word} " not in copy
    ]
    return found


STOPWORDS = set("a an and are as at be by for from has have in is it its of on or our "
                "that the their this to we with you your".split())
# Sign-up requests are not factual claims (unless they contain a number).
INVITATION = re.compile(r"(join|subscribe|sign up)\b[^0-9]*$")


def missing_words(claim: str, source: str, window: int = 40) -> list[str]:
    """Claim words not found close together on the page; [] means all were found."""
    stem = lambda w: w[:-1] if len(w) > 3 and w.endswith("s") else w
    wanted = {stem(w) for w in normalize(claim).split() if w not in STOPWORDS}
    words = [stem(w) for w in source.split()]
    best = wanted
    for start in range(max(1, len(words) - window + 1)):
        left = wanted - set(words[start : start + window])
        if len(left) < len(best):
            best = left
    return sorted(best)


async def check_claims(
    variants: list[dict], evidence: str, generate_json, page_text: str = ""
) -> list[list[str]]:
    copy = [
        {"variant": i, **{k: v[k] for k in COPY_FIELDS}}
        for i, v in enumerate(variants, 1)
    ]
    prompt = f"""You are a strict fact checker for marketing copy.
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

    # The code checks the whole page; the model only sees a shorter part.
    website = f"{evidence} {page_text}"
    try:
        report = await generate_json("Claim Check", prompt, ClaimReport, max_tokens=1800)
    except AllProvidersFailed:
        return [rule_warnings(v, website) + [UNCHECKED] for v in variants]

    source = normalize(website)
    warnings = [[] for _ in variants]
    for item in report["claims"]:
        claim = item["claim"]
        if INVITATION.match(normalize(claim)) or on_site(claim, source):
            continue
        quote = normalize(item["quote"])
        missing = missing_words(claim, source)
        # The model often misquotes. If it judged the claim supported and the
        # words really are together on the page, accept it.
        if item["supported"] and ((quote and quote in source) or not missing):
            continue
        if not item["supported"]:
            problem = item["reason"] or "the website text does not fully support this."
        else:
            problem = "could not confirm these words on the page: " + ", ".join(missing[:5])
        warnings[item["variant"] - 1].append(f"“{claim}”: {problem}")

    listed = {item["variant"] for item in report["claims"]}
    for index, found in enumerate(warnings, 1):
        if index not in listed:
            found.append(NO_CLAIMS)
    for found, variant in zip(warnings, variants):
        found.extend(rule_warnings(variant, website))
    return warnings