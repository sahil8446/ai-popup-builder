from fastapi.testclient import TestClient

from app import limits, popups
from app.main import app


def test_accounts_and_dashboard(monkeypatch, tmp_path):
    app.dependency_overrides.clear()  # use real tokens here
    limits._hits.clear()
    monkeypatch.setattr(popups, "DB_PATH", tmp_path / "t.db")
    client = TestClient(app)
    popup = dict(headline="h", body="b", cta="c", popupBg="#ffffff", buttonBg="#000000")
    assert client.post("/api/popups", json=popup).status_code == 401

    def account(path, email, password="password123"):
        return client.post(f"/api/auth/{path}", json={"email": email, "password": password})

    def header(email):
        return {"Authorization": f"Bearer {account('register', email).json()['token']}"}

    first, second = header("a@b.com"), header("c@d.com")
    assert account("register", "a@b.com").status_code == 409
    assert account("login", "a@b.com", "wrongpassword").status_code == 401
    assert account("login", "a@b.com").status_code == 200

    live = client.post("/api/popups", json=popup, headers=first).json()
    assert len(client.get("/api/my/popups", headers=first).json()) == 1
    assert client.get("/api/my/popups", headers=second).json() == []
    delete = f"/api/popups/{live['id']}/delete"
    assert client.post(delete, headers=second).status_code == 404
    assert client.post(delete, headers=first).status_code == 200
    assert client.get(f"/api/popups/{live['id']}").status_code == 404