from __future__ import annotations

import json
import uuid

from fastapi.testclient import TestClient

from study_trace import storage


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


def test_undiscarded_draft_blocks_migration_and_can_be_recovered_then_discarded():
    draft_id = str(uuid.uuid4())
    drafts = storage.get_data_dir() / "checkin-drafts"
    drafts.mkdir(parents=True)
    path = drafts / f"{draft_id}.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "draft_id": draft_id,
                "task_id": "phase2-t0-01",
                "checkpoint_id": "phase2-t0-01-cp01",
                "saved_record_id": None,
            }
        ),
        encoding="utf-8",
    )
    client, settings = _client()
    with client:
        headers = _headers(client, settings)
        preflight = client.get("/api/v1/maintenance/migration/preflight")
        assert preflight.status_code == 200
        assert preflight.json()["ok"] is False
        assert preflight.json()["undiscarded_drafts"] == [path.name]

        recovered = client.get(f"/api/v1/closeout/drafts/{draft_id}")
        assert recovered.status_code == 200
        assert recovered.json()["draft"]["draft_id"] == draft_id

        discarded = client.delete(
            f"/api/v1/closeout/drafts/{draft_id}",
            headers={**headers, "If-Match": recovered.headers["etag"]},
        )
        assert discarded.status_code == 204
        assert client.get("/api/v1/maintenance/migration/preflight").json()["ok"] is True


def test_malformed_draft_fails_migration_closed():
    drafts = storage.get_data_dir() / "checkin-drafts"
    drafts.mkdir(parents=True)
    (drafts / "broken.json").write_text("{", encoding="utf-8")

    client, settings = _client()
    with client:
        _headers(client, settings)
        preflight = client.get("/api/v1/maintenance/migration/preflight")

    assert preflight.status_code == 200
    assert preflight.json()["ok"] is False
    assert preflight.json()["undiscarded_drafts"] == ["broken.json"]


def test_health_exposes_only_sanitized_diagnostics():
    client, settings = _client()
    with client:
        session = client.get("/api/v1/session").json()
        rejected = client.post(
            "/api/v1/maintenance/migration",
            headers={"Origin": settings.origin, "X-CSRF-Token": session["csrfToken"]},
            json={"confirmation": "http://host/path?token=SECRET"},
        )
        response = client.get("/api/v1/integrations/health")

    assert rejected.status_code == 422
    assert response.status_code == 200
    body = response.json()
    assert body["diagnostics"] == {
        "recent_service_errors": [{
            "request_id": rejected.headers["X-Request-ID"],
            "code": "migration_confirmation_invalid",
            "status": 422,
        }]
    }
    assert "path" not in response.text.lower()
    assert "token" not in response.text.lower()
    assert "SECRET" not in response.text


def test_integration_health_uses_study_assistant_api_url(monkeypatch):
    from study_trace.application import integrations

    monkeypatch.delenv("STUDY_ASSISTANT_URL", raising=False)
    monkeypatch.setenv("STUDY_ASSISTANT_API_URL", "http://assistant:8000")

    assert integrations.health()["study_assistant"]["configured"] is True

    monkeypatch.delenv("STUDY_ASSISTANT_API_URL")
    assert integrations.health()["study_assistant"]["configured"] is False
