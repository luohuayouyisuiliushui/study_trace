from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tests.test_application_closeout import GREEN_TEXT, _card
from tests.test_ai_checkin import _capability_card


def _client(monkeypatch, card):
    from study_trace.application import closeout as closeout_service
    from study_trace.web_api.app import create_app
    from study_trace.web_api.config import WebSettings
    from study_trace.web_api.routes import daily

    plan = {"state": "ready", "cards": [card]}
    monkeypatch.setattr(daily.daily_service, "get_daily_plan", lambda **_kwargs: plan)
    monkeypatch.setattr(closeout_service, "get_daily_plan", lambda **_kwargs: plan)
    settings = WebSettings(enforce_loopback=False)
    return TestClient(create_app(settings), base_url=settings.origin), settings


def _headers(client, settings):
    session = client.get("/api/v1/session").json()
    return {
        "Origin": settings.origin,
        "X-CSRF-Token": session["csrfToken"],
    }


def test_evidence_api_edits_only_current_declared_file(tmp_path: Path, monkeypatch):
    client, settings = _client(monkeypatch, _card(tmp_path))

    with client:
        headers = _headers(client, settings)
        missing = client.get("/api/v1/evidence")
        assert missing.status_code == 200
        assert missing.json()["exists"] is False

        written = client.put(
            "/api/v1/evidence",
            headers={**headers, "If-Match": missing.headers["etag"]},
            json={"text": GREEN_TEXT},
        )
        assert written.status_code == 200
        assert written.json()["text"] == GREEN_TEXT

        stale = client.put(
            "/api/v1/evidence",
            headers={**headers, "If-Match": missing.headers["etag"]},
            json={"text": "overwrite"},
        )
        assert stale.status_code == 409

        verified = client.get("/api/v1/evidence/verification")

    assert verified.status_code == 200
    assert verified.json()["status"] == "pass"
    assert (tmp_path / "lab" / "evidence" / "cp01.txt").read_text(
        encoding="utf-8"
    ) == GREEN_TEXT


def test_evidence_api_rejects_browser_path_and_checkpoint_fields(tmp_path: Path, monkeypatch):
    client, settings = _client(monkeypatch, _card(tmp_path))

    with client:
        headers = _headers(client, settings)
        missing = client.get("/api/v1/evidence")
        response = client.put(
            "/api/v1/evidence",
            headers={**headers, "If-Match": missing.headers["etag"]},
            json={
                "text": GREEN_TEXT,
                "path": str(tmp_path / "outside.txt"),
                "checkpointId": "phase2-t9-99-cp99",
            },
        )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "request_validation_failed"
    assert str(tmp_path / "outside.txt") not in response.text
    assert not (tmp_path / "outside.txt").exists()


def test_capability_verification_without_timer_reports_missing_requirement(
    tmp_path: Path,
    monkeypatch,
):
    client, settings = _client(monkeypatch, _capability_card(tmp_path))

    with client:
        _headers(client, settings)
        response = client.get("/api/v1/evidence/verification")

    assert response.status_code == 200
    assert response.json()["status"] == "missing"
    assert response.json()["errors"] == ["没有可验证的计时会话"]
    assert response.json()["action_id"] == "task:phase2-t0-01:r2:capability-gate"
