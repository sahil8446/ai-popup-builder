from fastapi.testclient import TestClient

from app import limits, popups
from app.main import app


def test_stats(monkeypatch, tmp_path):
    limits._hits.clear()
    monkeypatch.setattr(popups, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(popups, "send_welcome", lambda *a: None)
    client = TestClient(app)
    live = client.post("/api/popups", json=dict(
        headline="h", body="b", cta="c", popupBg="#ffffff", buttonBg="#000000")).json()
    url = f"/api/popups/{live['id']}"
    for kind in ("view", "view", "dismiss"):
        assert client.post(url + "/events", content=f'{{"kind":"{kind}"}}').status_code == 200
    assert client.post(url + "/events", content='{"kind":"signup"}').status_code == 422
    client.post(url + "/subscribers", content='{"email":"a@b.com","consent":true}')
    data = client.get(url + "/stats", headers={"X-Owner-Key": live["key"]}).json()
    assert data == {"views": 2, "signups": 1, "dismissals": 1, "conversion": 50.0}