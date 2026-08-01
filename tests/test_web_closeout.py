from __future__ import annotations

import datetime as dt
from pathlib import Path

from fastapi.testclient import TestClient

from study_trace import joplin_api, session_timer, storage
from tests.test_application_closeout import GREEN_TEXT, _card
from tests.test_ai_checkin import _capability_card, _stop_capability_timer
from tests.test_task_evidence import init_capability_repository


def _client(monkeypatch, card):
    from study_trace.application import closeout as closeout_service
    from study_trace.web_api.app import create_app
    from study_trace.web_api.config import WebSettings
    from study_trace.web_api.routes import daily

    plan = {"state": "ready", "cards": [card]}
    monkeypatch.setattr(daily.daily_service, "get_daily_plan", lambda **_kwargs: plan)
    monkeypatch.setattr(closeout_service, "get_daily_plan", lambda **_kwargs: plan)
    monkeypatch.setattr(
        joplin_api,
        "get_or_create_task_note",
        lambda _task: (_ for _ in ()).throw(joplin_api.JoplinError("offline")),
    )
    settings = WebSettings(enforce_loopback=False)
    return TestClient(create_app(settings), base_url=settings.origin), settings


def _headers(client, settings):
    session = client.get("/api/v1/session").json()
    return {
        "Origin": settings.origin,
        "X-CSRF-Token": session["csrfToken"],
    }


def _stop_matching_timer():
    started = dt.datetime(2026, 8, 1, 20, 0, tzinfo=dt.timezone.utc)
    session_timer.start("phase2-t0-01", "phase2-t0-01-cp01", now=started)
    session_timer.stop(now=started + dt.timedelta(minutes=30))


def test_closeout_api_prepares_and_confirms_current_checkpoint(tmp_path: Path, monkeypatch):
    card = _card(tmp_path)
    client, settings = _client(monkeypatch, card)
    green = tmp_path / "lab" / "evidence" / "cp01.txt"
    green.parent.mkdir(parents=True)
    green.write_text(GREEN_TEXT, encoding="utf-8")
    _stop_matching_timer()

    with client:
        headers = _headers(client, settings)
        plan = client.get("/api/v1/daily-plan")
        prepared = client.post(
            "/api/v1/closeout/drafts",
            headers={**headers, "If-Match": plan.headers["etag"]},
            json={"useAi": False},
        )
        assert prepared.status_code == 201
        assert "source_bundle" not in prepared.json()["draft"]
        draft_id = prepared.json()["draft"]["draft_id"]

        confirmed = client.post(
            f"/api/v1/closeout/drafts/{draft_id}/confirm",
            headers={**headers, "If-Match": prepared.headers["etag"]},
            json={
                "confirmed": True,
                "outcome": "done",
                "outcomeSummary": "完成预测与验证",
                "blocker": "",
                "supportLevel": "独立",
                "theoryGatePassed": True,
                "theoryNotes": "闭卷解释通过",
            },
        )

    assert confirmed.status_code == 200
    assert confirmed.json()["record"]["authority"] == "confirmed_closeout_v1"
    assert confirmed.json()["record"]["checkpoint_results"] == {
        "phase2-t0-01-cp01": "done"
    }
    assert confirmed.json()["joplin"]["state"] == "unavailable"
    assert len(storage.load_all()) == 1


def test_closeout_api_rejects_browser_session_and_evidence_injection(tmp_path: Path, monkeypatch):
    card = _card(tmp_path)
    client, settings = _client(monkeypatch, card)
    _stop_matching_timer()

    with client:
        headers = _headers(client, settings)
        plan = client.get("/api/v1/daily-plan")
        prepared = client.post(
            "/api/v1/closeout/drafts",
            headers={**headers, "If-Match": plan.headers["etag"]},
            json={"useAi": False},
        )
        draft_id = prepared.json()["draft"]["draft_id"]
        response = client.post(
            f"/api/v1/closeout/drafts/{draft_id}/confirm",
            headers={**headers, "If-Match": prepared.headers["etag"]},
            json={
                "confirmed": True,
                "outcome": "partial",
                "outcomeSummary": "伪造",
                "blocker": "",
                "supportLevel": "独立",
                "theoryGatePassed": False,
                "theoryNotes": "",
                "evidence": [str(tmp_path / "outside.txt")],
                "session": {"session_id": "forged"},
            },
        )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "request_validation_failed"
    assert storage.load_all() == []


def test_closeout_api_falls_back_to_local_questions_when_ai_fails(
    tmp_path: Path,
    monkeypatch,
):
    from study_trace import ai_checkin

    card = _card(tmp_path)
    client, settings = _client(monkeypatch, card)
    monkeypatch.setattr(
        ai_checkin,
        "_call_model",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            ai_checkin.CheckinError("AI offline")
        ),
    )

    with client:
        headers = _headers(client, settings)
        plan = client.get("/api/v1/daily-plan")
        response = client.post(
            "/api/v1/closeout/drafts",
            headers={**headers, "If-Match": plan.headers["etag"]},
            json={"useAi": True},
        )

    assert response.status_code == 201
    draft = response.json()["draft"]
    assert any("已退回本地提问流程" in warning for warning in draft["warnings"])
    assert "这个检查点今天实际完成了什么？" in draft["questions"]
    assert storage.load_all() == []


def test_closeout_receipt_sanitizes_joplin_credentials(tmp_path: Path, monkeypatch):
    card = _card(tmp_path)
    client, settings = _client(monkeypatch, card)
    green = tmp_path / "lab" / "evidence" / "cp01.txt"
    green.parent.mkdir(parents=True)
    green.write_text(GREEN_TEXT, encoding="utf-8")
    _stop_matching_timer()
    monkeypatch.setattr(
        joplin_api,
        "get_or_create_task_note",
        lambda _task: (_ for _ in ()).throw(
            joplin_api.JoplinError("http://127.0.0.1:41184/ping?token=SECRET&x=1")
        ),
    )

    with client:
        headers = _headers(client, settings)
        plan = client.get("/api/v1/daily-plan")
        prepared = client.post(
            "/api/v1/closeout/drafts",
            headers={**headers, "If-Match": plan.headers["etag"]},
            json={"useAi": False},
        )
        response = client.post(
            f"/api/v1/closeout/drafts/{prepared.json()['draft']['draft_id']}/confirm",
            headers={**headers, "If-Match": prepared.headers["etag"]},
            json={
                "confirmed": True,
                "outcome": "done",
                "outcomeSummary": "完成预测与验证",
                "blocker": "",
                "supportLevel": "独立",
                "theoryGatePassed": True,
                "theoryNotes": "闭卷解释通过",
            },
        )

    assert response.status_code == 200
    assert response.json()["joplin"]["state"] == "unavailable"
    assert "SECRET" not in response.text
    assert "token=" not in response.text.lower()
    assert "127.0.0.1:41184" not in response.text


def test_public_draft_sanitizes_legacy_joplin_error():
    from study_trace.application import closeout as closeout_service

    public = closeout_service._public_draft({
        "draft_id": "draft-1",
        "joplin_sync": {
            "state": "failed",
            "error": "http://127.0.0.1:41184/ping?token=SECRET",
        },
    })

    assert public["joplin_sync"] == {"state": "failed", "error": "Joplin 同步失败"}


def test_closeout_api_confirms_capability_without_accepting_protected_fields(
    tmp_path: Path,
    monkeypatch,
):
    init_capability_repository(tmp_path)
    card = _capability_card(tmp_path)
    _stop_capability_timer()
    client, settings = _client(monkeypatch, card)

    with client:
        headers = _headers(client, settings)
        plan = client.get("/api/v1/daily-plan")
        prepared = client.post(
            "/api/v1/closeout/drafts",
            headers={**headers, "If-Match": plan.headers["etag"]},
            json={"useAi": False},
        )
        draft_id = prepared.json()["draft"]["draft_id"]
        confirmed = client.post(
            f"/api/v1/closeout/drafts/{draft_id}/confirm",
            headers={**headers, "If-Match": prepared.headers["etag"]},
            json={
                "confirmed": True,
                "outcomeSummary": "独立重写并验证",
                "blocker": "",
                "nextAction": "",
                "supportLevel": "独立",
                "theoryGatePassed": True,
                "theoryNotes": "闭卷口述通过",
                "prediction": "打印顺序不固定",
                "observation": "三次运行顺序不同",
                "conclusion": "join 不约束此前打印顺序",
                "generativeHelpUsed": False,
            },
        )

    assert confirmed.status_code == 200
    record = confirmed.json()["record"]
    assert record["authority"] == "confirmed_closeout_v2"
    assert record["record_schema"] == "task-attempt-v2"
    assert record["evidence_level"] == "independent"
    assert record["outcome"] == "done"


def test_closeout_api_rejects_capability_outcome_override(
    tmp_path: Path,
    monkeypatch,
):
    init_capability_repository(tmp_path)
    card = _capability_card(tmp_path)
    _stop_capability_timer()
    client, settings = _client(monkeypatch, card)

    with client:
        headers = _headers(client, settings)
        plan = client.get("/api/v1/daily-plan")
        prepared = client.post(
            "/api/v1/closeout/drafts",
            headers={**headers, "If-Match": plan.headers["etag"]},
            json={"useAi": False},
        )
        response = client.post(
            f"/api/v1/closeout/drafts/{prepared.json()['draft']['draft_id']}/confirm",
            headers={**headers, "If-Match": prepared.headers["etag"]},
            json={
                "confirmed": True,
                "outcome": "done",
                "outcomeSummary": "伪造完成",
                "blocker": "",
                "supportLevel": "独立",
                "theoryGatePassed": True,
            },
        )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "closeout_invalid"
    assert storage.load_all() == []
