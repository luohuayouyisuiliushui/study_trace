from __future__ import annotations

import importlib
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from study_trace import storage
from study_trace.versioning import StateConflict, value_etag


PARITY = {
    "log": ("study_trace.application.records", "create_ordinary_record", "POST", "/api/v1/records/log"),
    "checkin": ("study_trace.application.records", "create_checkin", "POST", "/api/v1/records/checkin"),
    "overview": ("study_trace.application.analysis", "overview", "GET", "/api/v1/analysis/overview"),
    "weekly": ("study_trace.application.analysis", "weekly", "GET", "/api/v1/analysis/weekly"),
    "monthly": ("study_trace.application.analysis", "monthly", "GET", "/api/v1/analysis/monthly"),
    "trends": ("study_trace.application.analysis", "trends", "GET", "/api/v1/analysis/trends"),
    "summary": ("study_trace.application.analysis", "summary", "POST", "/api/v1/analysis/summary"),
    "syllabus": ("study_trace.application.analysis", "syllabus", "GET", "/api/v1/analysis/syllabus"),
    "report": ("study_trace.application.analysis", "report", "POST", "/api/v1/analysis/report"),
    "plan": ("study_trace.application.analysis", "plan", "GET", "/api/v1/plan"),
    "plan-check": ("study_trace.application.analysis", "plan_check", "GET", "/api/v1/plan/check"),
    "plan-export": ("study_trace.application.analysis", "plan_export", "POST", "/api/v1/plan/export"),
    "export": ("study_trace.application.records", "export_csv", "POST", "/api/v1/records/export"),
    "review list": ("study_trace.application.records", "due_reviews", "GET", "/api/v1/reviews"),
    "validate": ("study_trace.application.maintenance", "validate", "GET", "/api/v1/maintenance/validate"),
    "migrate-legacy": ("study_trace.application.maintenance", "migrate_legacy", "POST", "/api/v1/maintenance/migration"),
}


@pytest.mark.parametrize("_command,item", PARITY.items())
def test_cli_parity_operations_have_application_function_and_route(_command, item):
    module_name, function_name, method, path = item
    assert callable(getattr(importlib.import_module(module_name), function_name))
    from study_trace.web_api.app import create_app
    from study_trace.web_api.config import WebSettings

    settings = WebSettings(enforce_loopback=False)
    with TestClient(create_app(settings), base_url=settings.origin) as client:
        response = client.request(method, path)
    assert response.status_code == 403


def _client():
    from study_trace.web_api.app import create_app
    from study_trace.web_api.config import WebSettings

    settings = WebSettings(enforce_loopback=False)
    return TestClient(create_app(settings), base_url=settings.origin), settings


def _headers(client, settings):
    session = client.get("/api/v1/session").json()
    return {
        "Origin": settings.origin,
        "X-CSRF-Token": session["csrfToken"],
    }


def test_ordinary_rest_record_is_saved_without_phase_two_authority():
    client, settings = _client()
    with client:
        headers = _headers(client, settings)
        history = client.get("/api/v1/records")
        saved = client.post(
            "/api/v1/records/log",
            headers={**headers, "If-Match": history.headers["etag"]},
            json={
                "type": "rest",
                "restReason": "recovery",
                "notes": "sleep",
                "confirmed": True,
            },
        )

    assert saved.status_code == 201
    assert saved.json()["record"]["type"] == "rest"
    assert saved.json()["record"]["rest_reason"] == "recovery"
    assert "authority" not in saved.json()["record"]
    assert storage.load_all()[0]["type"] == "rest"
    assert storage.MARKER_FILE.is_file()


def test_ordinary_records_and_corrections_require_backend_confirmation():
    base = storage.add_record({
        "type": "study",
        "content": "base",
        "category": "coding",
        "blocks": [],
        "record_id": "ordinary-1",
    })
    client, settings = _client()
    with client:
        headers = _headers(client, settings)
        history = client.get("/api/v1/records")
        unconfirmed_log = client.post(
            "/api/v1/records/log",
            headers={**headers, "If-Match": history.headers["etag"]},
            json={"type": "study", "content": "not saved", "confirmed": False},
        )
        unconfirmed_correction = client.post(
            f"/api/v1/records/{base['record_id']}/corrections",
            headers={**headers, "If-Match": history.headers["etag"]},
            json={
                "changes": {"content": "not corrected"},
                "reason": "not confirmed",
                "confirmed": False,
            },
        )

    assert unconfirmed_log.status_code == 422
    assert unconfirmed_log.json()["error"]["code"] == "record_confirmation_required"
    assert unconfirmed_correction.status_code == 422
    assert unconfirmed_correction.json()["error"]["code"] == "correction_confirmation_required"
    assert storage.load_all() == [base]


def test_guided_checkin_previews_conditional_questions_before_confirmed_save():
    answers = {
        "type": "study",
        "record_date": "2026-08-01",
        "content": "复验线程生命周期",
        "duration_hours": 0.5,
        "blocker": "无",
        "evidence": [],
    }
    client, settings = _client()
    with client:
        headers = _headers(client, settings)
        first = client.post(
            "/api/v1/records/checkin/preview",
            headers=headers,
            json={"answers": {}},
        )
        preview = client.post(
            "/api/v1/records/checkin/preview",
            headers=headers,
            json={"answers": answers},
        )
        history = client.get("/api/v1/records")
        rejected = client.post(
            "/api/v1/records/checkin",
            headers={**headers, "If-Match": history.headers["etag"]},
            json={"answers": answers, "confirmed": False},
        )
        saved = client.post(
            "/api/v1/records/checkin",
            headers={**headers, "If-Match": history.headers["etag"]},
            json={"answers": answers, "confirmed": True},
        )

    assert first.status_code == 200
    assert first.json()["questions"][0]["key"] == "type"
    assert preview.status_code == 200
    assert preview.json()["review"]["ready"] is True
    assert preview.json()["review"]["record"]["content"] == "复验线程生命周期"
    assert rejected.status_code == 422
    assert rejected.json()["error"]["code"] == "checkin_confirmation_required"
    assert saved.status_code == 201
    assert saved.json()["record"]["content"] == "复验线程生命周期"
    assert "authority" not in saved.json()["record"]


def test_revocation_preview_reports_checkpoint_and_phase_impact(monkeypatch):
    from study_trace import plan_progress

    monkeypatch.setattr(
        plan_progress,
        "load_plan",
        lambda: {"phase_approvals": {"2": "2026-08-01"}},
    )
    base = storage.add_record({
        "type": "study",
        "record_id": "closeout-preview-1",
        "authority": "confirmed_closeout_v1",
        "task_id": "phase2-t0-01",
        "checkpoint_id": "phase2-t0-01-cp01",
        "checkpoint_results": {"phase2-t0-01-cp01": "done"},
        "duration_hours": 0.5,
        "duration_source": "study_trace_timer",
        "outcome": "partial",
        "outcome_summary": "checkpoint done",
        "content": "checkpoint done",
        "category": "coding",
        "blocks": [],
        "evidence": ["evidence/run.txt"],
    })
    client, _settings = _client()
    with client:
        client.get("/api/v1/session")
        response = client.get(
            f"/api/v1/records/{base['record_id']}/revocation-preview"
        )

    assert response.status_code == 200
    assert response.json()["impact"] == {
        "checkpoint_id": "phase2-t0-01-cp01",
        "checkpoint_will_reopen": True,
        "phase_id": 2,
        "reapproval_required": True,
    }


def test_audit_history_is_persistent_and_uses_physical_log_etag():
    base = storage.add_record(
        {
            "type": "study",
            "record_id": "closeout-1",
            "authority": "confirmed_closeout_v1",
            "task_id": "phase2-t0-01",
            "checkpoint_id": "phase2-t0-01-cp01",
            "checkpoint_results": {"phase2-t0-01-cp01": "done"},
            "duration_hours": 0.5,
            "duration_source": "study_trace_timer",
            "outcome": "done",
            "outcome_summary": "same",
            "content": "done",
            "category": "coding",
            "blocks": [],
            "evidence": ["evidence/run.txt"],
        }
    )
    client, settings = _client()
    with client:
        headers = _headers(client, settings)
        before = client.get("/api/v1/records")
        corrected = client.post(
            f"/api/v1/records/{base['record_id']}/corrections",
            headers={**headers, "If-Match": before.headers["etag"]},
            json={
                "changes": {"outcome_summary": "same"},
                "reason": "audit",
                "confirmed": True,
            },
        )
        assert corrected.status_code == 201
        assert corrected.headers["etag"] != before.headers["etag"]

        history = client.get("/api/v1/records")
        assert history.json()["audit_events"][0]["authority"] == "confirmed_correction_v1"
        revoked = client.post(
            f"/api/v1/records/{base['record_id']}/revocations",
            headers={**headers, "If-Match": history.headers["etag"]},
            json={"reason": "repeat", "checkpointConfirmation": "phase2-t0-01-cp01"},
        )
        assert revoked.status_code == 201
        latest = client.get("/api/v1/records")
        repeated = client.post(
            f"/api/v1/records/{base['record_id']}/revocations",
            headers={**headers, "If-Match": latest.headers["etag"]},
            json={"reason": "again", "checkpointConfirmation": "phase2-t0-01-cp01"},
        )

    assert repeated.status_code == 409
    assert [record["type"] for record in storage.load_all()[:2]] == [
        "closeout_revocation",
        "record_correction",
    ]


def test_plan_check_rejects_browser_filesystem_parameter():
    client, settings = _client()
    with client:
        _headers(client, settings)
        response = client.get("/api/v1/plan/check?source_dir=C:/private")

    assert response.status_code == 422


def test_authenticated_analysis_and_export_routes_execute_in_isolated_data_dir():
    client, settings = _client()
    with client:
        headers = _headers(client, settings)
        for path in (
            "/api/v1/analysis/overview",
            "/api/v1/analysis/weekly",
            "/api/v1/analysis/monthly",
            "/api/v1/analysis/trends",
            "/api/v1/analysis/syllabus",
            "/api/v1/plan",
            "/api/v1/plan/check",
            "/api/v1/reviews",
            "/api/v1/maintenance/validate",
        ):
            response = client.get(path)
            assert response.status_code == 200, (path, response.text)

        summary = client.post("/api/v1/analysis/summary", headers=headers)
        assert summary.status_code == 200
        for path in (
            "/api/v1/analysis/report",
            "/api/v1/plan/export",
            "/api/v1/records/export",
        ):
            response = client.post(path, headers=headers)
            assert response.status_code == 200, (path, response.text)
            exported = storage.get_data_dir() / "exports" / response.json()["download"]
            assert exported.is_file()
            assert exported.parent == storage.get_data_dir() / "exports"


def test_record_service_checks_reviewed_etag_inside_the_storage_lock():
    from study_trace.application import records as service

    reviewed = value_etag(storage.load_all())

    def save(content: str):
        try:
            return service.create_ordinary_record(
                {"content": content, "category": "coding"},
                expected_version=reviewed,
            )
        except StateConflict as error:
            return error

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(save, ["one", "two"]))

    assert sum(isinstance(result, dict) for result in results) == 1
    assert sum(isinstance(result, StateConflict) for result in results) == 1
    assert len(storage.load_all()) == 1
