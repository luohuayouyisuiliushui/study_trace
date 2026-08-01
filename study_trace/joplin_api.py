"""Small Joplin Data API client with append-only confirmed writes."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path


DEFAULT_URL = "http://127.0.0.1:41184"
DEFAULT_SHARED_ENV = Path("C:/.a/study-assistant/server/.env")


class JoplinError(RuntimeError):
    """Joplin is unavailable or returned an invalid response."""


def _config() -> tuple[str, str]:
    shared_token = ""
    if DEFAULT_SHARED_ENV.is_file():
        try:
            for line in DEFAULT_SHARED_ENV.read_text(encoding="utf-8").splitlines():
                if line.strip().startswith("JOPLIN_TOKEN="):
                    shared_token = line.split("=", 1)[1].strip()
                    break
        except OSError:
            pass
    return (
        os.environ.get("JOPLIN_API_URL", DEFAULT_URL).rstrip("/"),
        (os.environ.get("JOPLIN_TOKEN") or shared_token).strip(),
    )


def _request(method: str, path: str, payload: dict | None = None) -> dict:
    base_url, token = _config()
    if not token:
        raise JoplinError("未配置 JOPLIN_TOKEN")
    separator = "&" if "?" in path else "?"
    url = f"{base_url}{path}{separator}token={urllib.parse.quote(token)}"
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            raw = response.read().decode("utf-8")
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise JoplinError(f"无法连接 Joplin Data API: {error}") from error
    try:
        result = json.loads(raw) if raw else {}
    except json.JSONDecodeError as error:
        raise JoplinError("Joplin 返回了无效 JSON") from error
    if not isinstance(result, dict):
        raise JoplinError("Joplin 返回格式无效")
    return result


def ping() -> bool:
    try:
        base_url, _ = _config()
        with urllib.request.urlopen(f"{base_url}/ping", timeout=2) as response:
            return response.read().decode("utf-8").strip() == "JoplinClipperServer"
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def find_task_note(task_id: str) -> dict | None:
    query = urllib.parse.quote(f'"[{task_id}]"')
    result = _request("GET", f"/search?query={query}&type=note&fields=id,title")
    items = result.get("items", [])
    if not isinstance(items, list):
        return None
    return next(
        (item for item in items if isinstance(item, dict) and f"[{task_id}]" in str(item.get("title"))),
        None,
    )


def create_task_note(task: dict) -> dict:
    title = f"[{task['id']}] {task['title']}"
    body = "\n".join(
        [
            f"# {title}",
            "",
            "## 运行前预测",
            "",
            "## 理论检查与回答",
            "",
            "## 实验观察",
            "",
            "## 纠正与总结",
            "",
        ]
    )
    return _request("POST", "/notes", {"title": title, "body": body})


def get_or_create_task_note(task: dict) -> dict:
    return find_task_note(task["id"]) or create_task_note(task)


def get_task_note(note_id: str, task_id: str) -> dict | None:
    """Return a cached note only when its title is owned by the task."""
    note = _request(
        "GET",
        f"/notes/{urllib.parse.quote(note_id)}?fields=id,title",
    )
    expected = f"[{task_id}]"
    return note if expected in str(note.get("title") or "") else None


def open_note(note_id: str) -> bool:
    if not note_id:
        raise JoplinError("缺少 Joplin note id")
    return webbrowser.open(f"joplin://x-callback-url/openNote?id={urllib.parse.quote(note_id)}")


def append_confirmed(note_id: str, markdown: str, *, confirmed: bool) -> dict:
    if confirmed is not True:
        raise JoplinError("追加 Joplin 笔记前需要明确确认")
    note = _request("GET", f"/notes/{urllib.parse.quote(note_id)}?fields=id,title,body")
    current = str(note.get("body") or "")
    addition = markdown.strip()
    if not addition:
        return note
    body = current.rstrip() + "\n\n" + addition + "\n"
    return _request("PUT", f"/notes/{urllib.parse.quote(note_id)}", {"body": body})
