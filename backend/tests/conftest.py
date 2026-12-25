import pytest

from app.auth import current_user
from app.main import app


@pytest.fixture(autouse=True)
def logged_in():
    app.dependency_overrides[current_user] = lambda: "owner@example.com"
    yield
    app.dependency_overrides.clear()