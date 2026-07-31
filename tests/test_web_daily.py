from __future__ import annotations

from fastapi.testclient import TestClient


def _plan():
    return {
        "state": "ready",
        "date": "2026-08-01",
        "cards": [
            {
                "id": "phase2-t0-01",
                "current_checkpoint": {"id": "phase2-t0-01-cp01"},
            }
        ],
    }


def _client(monkeypatch):
    from study_trace.web_api.app import create_app
    from study_trace.web_api.config import WebSettings
    from study_trace.web_api.routes import daily

    monkeypatch.setattr(daily.daily_service, "get_daily_plan", lambda **_kwargs: _plan())
    settings = WebSettings(enforce_loopback=False)
    return TestClient(create_app(settings), base_url=settings.origin), settings


def test_identity_is_public_and_versioned(monkeypatch):
    client, _settings = _client(monkeypatch)

    with client:
        response = client.get("/api/v1/identity")

    assert response.status_code == 200
    assert response.json() == {"application": "study_trace", "apiVersion": "v1"}


def test_production_disables_openapi(monkeypatch):
    client, _settings = _client(monkeypatch)

    with client:
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404


def test_daily_plan_requires_session_and_returns_etag(monkeypatch):
    client, _settings = _client(monkeypatch)

    with client:
        denied = client.get("/api/v1/daily-plan")
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "session_required"

        client.get("/api/v1/session")
        first = client.get("/api/v1/daily-plan?readiness=low&stop_at=22:10")
        second = client.get("/api/v1/daily-plan?readiness=low&stop_at=22:10")

    assert first.status_code == 200
    assert first.json()["cards"][0]["current_checkpoint"]["id"] == "phase2-t0-01-cp01"
    assert first.headers["etag"].startswith('"sha256-')
    assert second.headers["etag"] == first.headers["etag"]
