"""Fixtures. The application seams and fakes live in tests/support.py."""
import pytest

from tests.support import DEMO_PASSWORD, SUBMITTER, FakeLLM, FakeWeb, drain_jobs, make_app, reset_state



@pytest.fixture
def llm(monkeypatch):
    import anthropic
    fake = FakeLLM()
    monkeypatch.setattr(anthropic, "Anthropic", fake.client_factory)
    return fake


@pytest.fixture(autouse=True)
def web(monkeypatch):
    """Always on: no test can reach the real network."""
    import time

    import requests
    fake = FakeWeb()
    monkeypatch.setattr(requests.sessions.Session, "request",
                        lambda session, method, url, **kwargs: fake.request(method, url, **kwargs))
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    return fake


@pytest.fixture
def client(llm):
    from fastapi.testclient import TestClient
    reset_state()
    with TestClient(make_app()) as test_client:
        yield test_client


@pytest.fixture
def auth(client):
    """auth(email) -> headers for that demo user."""
    cache = {}

    def _headers(email, password=DEMO_PASSWORD):
        if email not in cache:
            resp = client.post("/api/auth/login", json={"email": email, "password": password})
            assert resp.status_code == 200, resp.text
            cache[email] = {"Authorization": f"Bearer {resp.json()['token']}"}
        return cache[email]

    return _headers


@pytest.fixture
def submit(client, auth):
    """submit(...) -> submission id, with background analysis finished."""

    def _submit(email=SUBMITTER, title="Spring campaign", text="Get 0% intro APR on the best card. Terms apply.",
                regulations="udaap,tila", run_conflict="false", **extra):
        data = {"title": title, "text": text, "regulations": regulations, "run_conflict": run_conflict, **extra}
        resp = client.post("/api/submissions", data=data, headers=auth(email))
        assert resp.status_code == 200, resp.text
        drain_jobs()
        return resp.json()["id"]

    return _submit
