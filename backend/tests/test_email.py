from fastapi.testclient import TestClient

from app import limits, popups
from app.main import app


def test_welcome_once_then_unsubscribe(monkeypatch, tmp_path):
    limits._hits.clear()
    monkeypatch.setattr(popups, "DB_PATH", tmp_path / "t.db")
    sent = []
    monkeypatch.setattr(popups, "send_welcome", lambda email, path: sent.append(path))
    client = TestClient(app)
    live = client.post("/api/popups", json=dict(
        headline="h", body="b", cta="c", popupBg="#ffffff", buttonBg="#000000")).json()
    url = f"/api/popups/{live['id']}"
    for _ in range(2):
        client.post(url + "/subscribers", content='{"email":"a@b.com","consent":true}')
    assert len(sent) == 1

    def rows():
        return client.get(url + "/subscribers.csv", headers={"X-Owner-Key": live["key"]}).text

    assert client.get(sent[0]).status_code == 200 and "a@b.com" in rows()
    assert client.post(sent[0] + "0").status_code == 403
    assert client.post(sent[0]).status_code == 200 and "a@b.com" not in rows()