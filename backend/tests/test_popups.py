import json

from fastapi.testclient import TestClient

from app import popups
from app.main import app

POPUP = dict(headline="h", body="b", cta="c", incentive="", popupBg="#ffffff", buttonBg="#204c3b")
OTHER = {"Origin": "https://shop.example"}


def test_publish_subscribe_export(monkeypatch, tmp_path):
    monkeypatch.setattr(popups, "DB_PATH", tmp_path / "t.db")
    client = TestClient(app)
    live = client.post("/api/popups", json=POPUP).json()
    url, owner = f"/api/popups/{live['id']}", {"X-Owner-Key": live["key"]}

    assert client.get(url, headers=OTHER).headers["access-control-allow-origin"] == "*"
    for email in ("A@b.com", "a@b.com"):
        r = client.post(url + "/subscribers", headers={**OTHER, "Content-Type": "text/plain"},
                        content=json.dumps({"email": email, "consent": True}))
        assert r.status_code == 200 and r.headers["access-control-allow-origin"] == "*"
    assert client.post(url + "/subscribers", content='{"email":"a@b.com"}').status_code == 422

    assert client.get(url + "/subscribers.csv", headers={"X-Owner-Key": "no"}).status_code == 403
    assert client.get(url + "/subscribers.csv", headers=owner).text.count("a@b.com") == 1
    assert client.post(url, json={**POPUP, "headline": "new"}, headers=owner).status_code == 200
    assert client.get(url).json()["headline"] == "new"
    assert client.post("/api/popups", json={**POPUP, "popupBg": "red;}"}).status_code == 422
    assert client.get("/embed.js").status_code == 200