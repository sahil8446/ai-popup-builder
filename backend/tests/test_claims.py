import asyncio

from app.claims import NO_CLAIMS, UNCHECKED, check_claims
from app.llm.manager import AllProvidersFailed

VARIANTS = [dict(headline="h", body="b", cta="c", incentive="")] * 3
EVIDENCE = '{"page_text": "We are 100% vegan with a Zero Plastic Footprint."}'


def claim(variant, text, quote, supported=True):
    return dict(variant=variant, claim=text, quote=quote, supported=supported, reason="")


def test_grounding():
    async def fake(*args, **kwargs):
        return {"claims": [
            claim(1, "vegan", "100% vegan"),
            claim(2, "pet-friendly", "safe for pets"),  # invented quote
            claim(2, "zero plastic", "zero\u2011plastic footprint"),
            claim(2, "zero plastic packaging", "Zero Plastic Footprint", False),
        ]}

    one, two, three = asyncio.run(check_claims(VARIANTS, EVIDENCE, fake))
    assert one == []
    assert len(two) == 2 and "pet-friendly" in two[0]
    assert three == [NO_CLAIMS]


def test_checker_outage_is_visible():
    async def fail(*args, **kwargs):
        raise AllProvidersFailed("down")

    assert asyncio.run(check_claims(VARIANTS, EVIDENCE, fail)) == [[UNCHECKED]] * 3


def test_rules_work_without_a_model():
    async def fail(*args, **kwargs):
        raise AllProvidersFailed("down")

    bad = dict(headline="Zero-Plastic Packaging", body="Clinically proven.", cta="c", incentive="")
    good = dict(headline="Zero plastic footprint", body="Vegan.", cta="c", incentive="")
    one, two = asyncio.run(check_claims([bad, good], EVIDENCE, fail))
    assert len(one) == 3 and two == [UNCHECKED]


def test_verbatim_wording_overrules_the_model():
    async def fake(*args, **kwargs):
        return {"claims": [claim(1, "Zero-Plastic Footprint", "", False)]}

    assert asyncio.run(check_claims(VARIANTS, "{}", fake, EVIDENCE))[0] == []


def test_misquotes_and_invitations_are_not_flagged():
    page = ("We curate result-driven solutions for pigmentation, acne, dry skin and "
            "sensitive skin in ONE bottle. Buy 2 @ 799 Use Code: BUY799")

    async def fake(*args, **kwargs):
        return {"claims": [
            claim(1, "Hyphen curates result-driven solutions for acne", "made up quote"),
            claim(1, "Join our newsletter", "", False),
            claim(1, "Buy 2 @ 799 with code BUY799", ""),
            claim(2, "Hyphen solutions cure eczema", "made up quote"),
        ]}

    variants = [dict(headline="Single bottle", body="b", cta="c", incentive="")] * 3
    one, two, _ = asyncio.run(check_claims(variants, "Hyphen", fake, page))
    assert one == []
    assert len(two) == 1 and "eczema" in two[0]