from fastapi.testclient import TestClient

from app import limits
from app.main import app


def test_generate_is_limited():
    limits._hits.clear()
    client = TestClient(app)
    codes = [client.post("/api/generate", json={}).status_code for _ in range(6)]
    limits._hits.clear()
    assert codes == [422] * 5 + [429]