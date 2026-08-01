"""Allowlisted operating-system entry actions for the current card."""

from __future__ import annotations

import os
import webbrowser
from pathlib import Path
from urllib.parse import urlsplit

from study_trace import daily_plan, joplin_api
from study_trace.application import daily as daily_service
from study_trace.workspace import DEFAULT_WORK_ROOT, PracticeWorkspace


class LocalActionError(RuntimeError):
    """A local target is invalid or could not be opened."""

    def __init__(self, message: str, *, unavailable: bool = False) -> None:
        super().__init__(message)
        self.unavailable = unavailable


def _current_card() -> dict:
    return daily_service.require_current_card(daily_service.get_daily_plan())


def _opened(kind: str, label: str, result: bool) -> dict:
    if result is not True:
        raise LocalActionError(f"无法打开{label}", unavailable=True)
    return {"kind": kind, "opened": True, "label": label}


def _valid_theory_url(url: str, topic_id: str) -> bool:
    expected = urlsplit(daily_plan.ASSISTANT_WEB_URL)
    target = urlsplit(url)
    topic_path = target.fragment.split("?", 1)[0]
    return (
        target.scheme in {"http", "https"}
        and target.scheme == expected.scheme
        and target.netloc == expected.netloc
        and target.path in {"", "/"}
        and topic_path.startswith("/plan/")
        and topic_path.endswith(f"/topic/{topic_id}")
    )


def open_theory(topic_id: str) -> dict:
    card = _current_card()
    topic = next(
        (
            item
            for item in card.get("theory", [])
            if isinstance(item, dict) and item.get("topic_id") == topic_id
        ),
        None,
    )
    if topic is None:
        raise LocalActionError("理论主题不属于当前任务")
    url = str(topic.get("url") or "")
    if not _valid_theory_url(url, topic_id):
        raise LocalActionError("当前理论入口不在允许范围内")
    label = str(topic.get("title") or "理论主题")
    return _opened("theory", label, webbrowser.open(url))


def _open_path(path: Path) -> bool:
    if hasattr(os, "startfile"):
        os.startfile(str(path))
        return True
    return webbrowser.open(path.as_uri())


def open_workspace() -> dict:
    card = _current_card()
    task = card.get("task") or card
    workspace = PracticeWorkspace(card.get("workspace_root") or DEFAULT_WORK_ROOT)
    path = workspace.ensure_task_dir(task)
    return _opened(
        "workspace",
        str(task.get("title") or "当前任务工作目录"),
        _open_path(path),
    )


def open_joplin() -> dict:
    card = _current_card()
    task = card.get("task") or card
    label = str(
        card.get("joplin_title")
        or f"[{task.get('id', '')}] {task.get('title', '')}"
    ).strip()
    try:
        note = joplin_api.get_or_create_task_note(task)
        note_id = str(note.get("id") or "")
        if not note_id:
            raise joplin_api.JoplinError("Joplin 返回的任务笔记无效")
        result = joplin_api.open_note(note_id)
    except (joplin_api.JoplinError, OSError) as error:
        raise LocalActionError("Joplin 任务笔记不可用", unavailable=True) from error
    return _opened("joplin", label, result)
