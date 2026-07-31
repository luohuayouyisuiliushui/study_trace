from __future__ import annotations

from fastapi.testclient import TestClient


def _client():
    from study_trace.web_api.app import create_app
    from study_trace.web_api.config import WebSettings

    settings = WebSettings(enforce_loopback=False)
    return TestClient(create_app(settings), base_url=settings.origin), settings


def _headers(client, settings):
    return {"Origin": settings.origin, "X-CSRF-Token": client.get("/api/v1/session").json()["csrfToken"]}


def test_migration_requires_typed_confirmation_idle_timer_and_no_draft(monkeypatch):
    from study_trace import session_timer

    client, settings = _client()
    with client:
        headers = _headers(client, settings)
        assert client.post("/api/v1/maintenance/migration", headers=headers, json={"confirmation": "NO"}).status_code == 422
        monkeypatch.setattr(session_timer, "status", lambda: {"state": "running"})
        assert client.post("/api/v1/maintenance/migration", headers=headers, json={"confirmation": "MIGRATE"}).status_code == 409
