import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from app import main
from app.llm import manager
from app.llm.providers import provider_schema
from app.schemas import PopupSet

BRAND = dict.fromkeys(["brand_summary", "likely_audience", "tone", "value_proposition"], "x")


def popups(**change):
    base = dict(body="b", cta="c", incentive="", rationale="r", tone="t")
    return {"variants": [{**base, "name": f"n{i}", "headline": f"h{i}", **change} for i in range(3)]}


class Status(Exception):
    def __init__(self, code, text=""):
        super().__init__(text)
        self.status_code = code


@pytest.fixture
def stub(monkeypatch):
    manager._blocked.clear()
    calls = []
    monkeypatch.setattr(manager, "retry_delay", lambda c, e: 0 if c == "invalid_output" else None)
    for name in ("groq", "gemini", "openai"):
        monkeypatch.setattr(manager.settings, f"{name}_api_key", "test")
    monkeypatch.setattr(manager.settings, "ai_provider", "groq")
    monkeypatch.setattr(manager.settings, "fallback_providers", "gemini,openai")

    def use(**behaviour):
        for name, outcome in behaviour.items():
            async def call(prompt, schema, max_tokens, name=name, outcome=outcome):
                calls.append(name)
                if isinstance(outcome, Exception):
                    raise outcome
                return outcome if isinstance(outcome, str) else json.dumps(outcome)
            monkeypatch.setitem(manager.PROVIDERS, name, call)
        return calls

    return use


def run():
    return asyncio.run(manager.generate_json("Popup Generation", "p", PopupSet, 100))


def test_primary_success(stub):
    calls = stub(groq=popups())
    assert len(run()["variants"]) == 3 and calls == ["groq"]


@pytest.mark.parametrize("bad", [
    "not json", "", {"variants": popups()["variants"][:2]},
    popups(cta="c" * 33), popups(incentive="50% off"),
])
def test_bad_output_retries_then_falls_back(stub, bad):
    calls = stub(groq=bad, gemini=popups())
    run()
    assert calls == ["groq", "groq", "gemini"]


def test_all_fail_and_quota_is_not_retried(stub):
    calls = stub(groq=Status(429), gemini=Status(503),
                 openai=Status(429, "credit_balance_exhausted"))
    with pytest.raises(manager.AllProvidersFailed, match="quota_exhausted"):
        run()
    with pytest.raises(manager.AllProvidersFailed, match="skipped"):
        run()
    assert calls.count("openai") == 1


def test_schema_is_closed_and_inlined():
    text = json.dumps(provider_schema(PopupSet))
    assert "$ref" not in text and "maxLength" not in text
    assert text.count('"additionalProperties": false') == 2


def test_api_contract(stub, monkeypatch):
    async def site(url):
        return {"title": "t", "description": "d", "page_text": "p"}

    async def fake(operation, *args, **kwargs):
        if operation == "Claim Check":
            return {"claims": []}
        return BRAND if operation == "Brand Analysis" else popups()

    monkeypatch.setattr(main, "analyze_website", site)
    monkeypatch.setattr(main, "generate_json", fake)
    r = TestClient(main.app).post("/api/generate", json={"website_url": "https://example.com"})
    assert r.status_code == 200
    assert set(r.json()) == {"brand", "variants"} and len(r.json()["variants"]) == 3