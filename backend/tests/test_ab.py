from fastapi.testclient import TestClient

from app import limits, popups
from app.main import app

DESIGN = dict(headline="A", body="b", cta="c", popupBg="#ffffff", buttonBg="#000000")


def test_results_are_split_by_version(monkeypatch, tmp_path):
    limits._hits.clear()
    monkeypatch.setattr(popups, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(popups, "send_welcome", lambda *a: None)
    client = TestClient(app)
    live = client.post("/api/popups", json={**DESIGN, "variant_b": {**DESIGN, "headline": "B"}}).json()
    url = f"/api/popups/{live['id']}"
    assert client.get(url).json()["variant_b"]["headline"] == "B"
    for v in "abb":
        client.post(url + "/events", content=f'{{"kind":"view","variant":"{v}"}}')
    client.post(url + "/subscribers", content='{"email":"a@b.com","consent":true,"variant":"b"}')
    data = client.get(url + "/stats", headers={"X-Owner-Key": live["key"]}).json()
    assert data["views"] == 3 and data["signups"] == 1
    assert data["ab"]["a"]["views"] == 1 and data["ab"]["b"]["conversion"] == 50.0
    assert data["ab"]["verdict"].startswith("Not enough")


def test_verdict():
    def v(signups):
        return {"views": 500, "signups": signups}

    assert popups.verdict(v(20), v(45)) == "Version B is likely better."
    assert popups.verdict(v(20), v(24)).startswith("No clear winner")
    assert popups.verdict(v(0), v(0)).startswith("No clear winner")


def test_demo_page(monkeypatch, tmp_path):
    limits._hits.clear()
    monkeypatch.setattr(popups, "DB_PATH", tmp_path / "t.db")
    client = TestClient(app)
    live = client.post("/api/popups", json=DESIGN).json()
    page = client.get(f"/demo/{live['id']}?trigger=<bad>").text
    assert f'data-popup="{live["id"]}"' in page and 'data-trigger="delay"' in page
    assert client.get("/demo/unknown").status_code == 404