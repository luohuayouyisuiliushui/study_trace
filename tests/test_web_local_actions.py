from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient


THEORY_URL = "http://localhost:5270/#/plan/plan-1/topic/topic-1?practice=1"


def _plan(work_root: Path) -> dict:
    task = {
        "id": "phase2-t0-01",
        "title": "线程生命周期",
        "workdir": "~/work/labs/thread",
    }
    return {
        "state": "ready",
        "cards": [
            {
                **task,
                "task": task,
                "workspace_root": str(work_root),
                "host_workdir": str(work_root / "labs" / "thread"),
                "current_checkpoint": {"id": "phase2-t0-01-cp01"},
                "theory": [
                    {
                        "topic_id": "topic-1",
                        "title": "多线程编程",
                        "url": THEORY_URL,
                    }
                ],
            }
        ],
    }


def test_local_actions_derive_every_target_from_current_card(tmp_path, monkeypatch):
    from study_trace.application import local_actions

    opened_urls = []
    opened_paths = []
    opened_notes = []
    monkeypatch.setattr(
        local_actions.daily_service,
        "get_daily_plan",
        lambda: _plan(tmp_path),
    )
    monkeypatch.setattr(
        local_actions.webbrowser,
        "open",
        lambda url: opened_urls.append(url) or True,
    )
    monkeypatch.setattr(
        local_actions,
        "_open_path",
        lambda path: opened_paths.append(path) or True,
    )
    monkeypatch.setattr(
        local_actions.joplin_api,
        "get_or_create_task_note",
        lambda task: {"id": "note-current", "title": f"[{task['id']}]"},
    )
    monkeypatch.setattr(
        local_actions.joplin_api,
        "open_note",
        lambda note_id: opened_notes.append(note_id) or True,
    )

    assert local_actions.open_theory("topic-1") == {
        "kind": "theory",
        "opened": True,
        "label": "多线程编程",
    }
    assert local_actions.open_workspace() == {
        "kind": "workspace",
        "opened": True,
        "label": "线程生命周期",
    }
    assert local_actions.open_joplin() == {
        "kind": "joplin",
        "opened": True,
        "label": "[phase2-t0-01] 线程生命周期",
    }
    assert opened_urls == [THEORY_URL]
    assert opened_paths == [(tmp_path / "labs" / "thread").resolve()]
    assert opened_paths[0].is_dir()
    assert opened_notes == ["note-current"]


def test_local_actions_reject_noncurrent_topic_and_never_accept_paths(tmp_path, monkeypatch):
    from study_trace.application import local_actions

    monkeypatch.setattr(
        local_actions.daily_service,
        "get_daily_plan",
        lambda: _plan(tmp_path),
    )

    with pytest.raises(local_actions.LocalActionError, match="当前任务"):
        local_actions.open_theory("not-current")

    assert local_actions.open_workspace.__code__.co_argcount == 0
    assert local_actions.open_joplin.__code__.co_argcount == 0


def test_local_action_routes_require_session_origin_and_csrf(monkeypatch):
    from study_trace.application import local_actions
    from study_trace.web_api.app import create_app
    from study_trace.web_api.config import WebSettings

    calls = []
    monkeypatch.setattr(
        local_actions,
        "open_theory",
        lambda topic_id: calls.append(("theory", topic_id)) or {
            "kind": "theory", "opened": True, "label": "多线程编程"
        },
    )
    monkeypatch.setattr(
        local_actions,
        "open_workspace",
        lambda: calls.append(("workspace", None)) or {
            "kind": "workspace", "opened": True, "label": "线程生命周期"
        },
    )
    monkeypatch.setattr(
        local_actions,
        "open_joplin",
        lambda: calls.append(("joplin", None)) or {
            "kind": "joplin", "opened": True, "label": "任务笔记"
        },
    )
    settings = WebSettings(enforce_loopback=False)
    with TestClient(create_app(settings), base_url=settings.origin) as client:
        denied = client.post("/api/v1/local-actions/workspace")
        session = client.get("/api/v1/session").json()
        headers = {
            "Origin": settings.origin,
            "X-CSRF-Token": session["csrfToken"],
        }
        theory = client.post(
            "/api/v1/local-actions/theory/topic-1",
            headers=headers,
        )
        workspace = client.post("/api/v1/local-actions/workspace", headers=headers)
        joplin = client.post("/api/v1/local-actions/joplin", headers=headers)

    assert denied.status_code == 403
    assert theory.status_code == workspace.status_code == joplin.status_code == 200
    assert calls == [
        ("theory", "topic-1"),
        ("workspace", None),
        ("joplin", None),
    ]
