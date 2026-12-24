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
    assert len(two) == 3 and "pet-friendly" in two[0]
    assert three == [NO_CLAIMS]


def test_checker_outage_is_visible():
    async def fail(*args, **kwargs):
        raise AllProvidersFailed("down")

    assert asyncio.run(check_claims(VARIANTS, EVIDENCE, fail)) == [[UNCHECKED]] * 3