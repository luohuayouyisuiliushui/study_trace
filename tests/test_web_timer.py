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
    from study_trace.application import timer as timer_service
    from study_trace.web_api.app import create_app
    from study_trace.web_api.config import WebSettings
    from study_trace.web_api.routes import daily

    monkeypatch.setattr(daily.daily_service, "get_daily_plan", lambda **_kwargs: _plan())
    monkeypatch.setattr(timer_service, "get_daily_plan", lambda **_kwargs: _plan())
    settings = WebSettings(enforce_loopback=False)
    return TestClient(create_app(settings), base_url=settings.origin), settings


def _mutation_headers(client, settings):
    session = client.get("/api/v1/session").json()
    return {
        "Origin": settings.origin,
        "X-CSRF-Token": session["csrfToken"],
    }


def test_timer_api_runs_current_checkpoint_state_machine(monkeypatch):
    client, settings = _client(monkeypatch)

    with client:
        headers = _mutation_headers(client, settings)
        plan = client.get("/api/v1/daily-plan")
        started = client.post(
            "/api/v1/timer/start",
            headers={**headers, "If-Match": plan.headers["etag"]},
            json={"stopAt": "22:10"},
        )
        assert started.status_code == 200
        assert started.json()["task_id"] == "phase2-t0-01"
        assert started.json()["checkpoint_id"] == "phase2-t0-01-cp01"

        running = client.get("/api/v1/timer")
        paused = client.post(
            "/api/v1/timer/pause",
            headers={**headers, "If-Match": running.headers["etag"]},
        )
        assert paused.status_code == 200
        assert paused.json()["state"] == "paused"

        stale = client.post(
            "/api/v1/timer/resume",
            headers={**headers, "If-Match": running.headers["etag"]},
        )
        assert stale.status_code == 409
        assert stale.json()["error"]["code"] == "state_conflict"

        resumed = client.post(
            "/api/v1/timer/resume",
            headers={**headers, "If-Match": paused.headers["etag"]},
        )
        assert resumed.status_code == 200
        assert resumed.json()["state"] == "running"

        stopped = client.post(
            "/api/v1/timer/stop",
            headers={**headers, "If-Match": resumed.headers["etag"]},
        )

    assert stopped.status_code == 200
    assert stopped.json()["state"] == "stopped"
    assert float(stopped.json()["elapsed_seconds"]) >= 0


def test_timer_start_requires_plan_etag(monkeypatch):
    client, settings = _client(monkeypatch)

    with client:
        headers = _mutation_headers(client, settings)
        response = client.post(
            "/api/v1/timer/start",
            headers=headers,
            json={},
        )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "state_conflict"


def test_timer_start_rejects_browser_supplied_task_authority(monkeypatch):
    client, settings = _client(monkeypatch)

    with client:
        headers = _mutation_headers(client, settings)
        plan = client.get("/api/v1/daily-plan")
        response = client.post(
            "/api/v1/timer/start",
            headers={**headers, "If-Match": plan.headers["etag"]},
            json={
                "taskId": "phase2-t9-99",
                "checkpointId": "phase2-t9-99-cp99",
                "actionId": "task:phase2-t9-99:r99:capability-gate",
            },
        )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "request_validation_failed"
    assert "phase2-t9-99" not in response.text


def test_timer_api_starts_the_server_derived_capability_action(monkeypatch):
    from study_trace.application import timer as timer_service
    from study_trace.web_api.routes import timer as timer_route

    capability = {
        "state": "ready",
        "date": "2026-08-01",
        "cards": [
            {
                "id": "phase2-t0-01",
                "task_id": "phase2-t0-01",
                "action_id": "task:phase2-t0-01:r2:capability-gate",
                "execution_model": "task-capability-v1",
                "focus_step": {"id": "phase2-t0-01-cp04"},
            }
        ],
    }
    client, settings = _client(monkeypatch)
    monkeypatch.setattr(timer_route.daily_service, "get_daily_plan", lambda **_kwargs: capability)
    monkeypatch.setattr(timer_service, "get_daily_plan", lambda **_kwargs: capability)

    with client:
        headers = _mutation_headers(client, settings)
        plan = client.get("/api/v1/daily-plan")
        started = client.post(
            "/api/v1/timer/start",
            headers={**headers, "If-Match": plan.headers["etag"]},
            json={},
        )

    assert started.status_code == 200
    assert started.json()["action_id"] == "task:phase2-t0-01:r2:capability-gate"
    assert started.json()["execution_model"] == "task-capability-v1"
    assert started.json()["focus_step_id"] == "phase2-t0-01-cp04"
    assert "checkpoint_id" not in started.json()
