import pytest

from study_trace import joplin_api


def test_create_task_note_uses_tagged_title(monkeypatch):
    calls = []
    monkeypatch.setattr(joplin_api, "_request", lambda method, path, payload=None: calls.append((method, path, payload)) or {"id": "n1"})
    note = joplin_api.create_task_note({"id": "phase2-t0-01", "title": "线程"})
    assert note["id"] == "n1"
    assert calls[0][2]["title"] == "[phase2-t0-01] 线程"


def test_append_requires_confirmation_and_never_overwrites_with_only_addition(monkeypatch):
    with pytest.raises(joplin_api.JoplinError, match="明确确认"):
        joplin_api.append_confirmed("n1", "new", confirmed=False)

    calls = []
    def request(method, path, payload=None):
        calls.append((method, path, payload))
        if method == "GET":
            return {"id": "n1", "title": "task", "body": "existing"}
        return {"id": "n1", "body": payload["body"]}
    monkeypatch.setattr(joplin_api, "_request", request)
    result = joplin_api.append_confirmed("n1", "new", confirmed=True)
    assert result["body"] == "existing\n\nnew\n"


def test_ping_degrades_when_joplin_is_not_running(monkeypatch):
    def fail(*_args, **_kwargs):
        raise OSError("offline")
    monkeypatch.setattr(joplin_api.urllib.request, "urlopen", fail)
    assert joplin_api.ping() is False


def test_get_task_note_rejects_a_note_owned_by_another_task(monkeypatch):
    monkeypatch.setattr(
        joplin_api,
        "_request",
        lambda *_args, **_kwargs: {"id": "n1", "title": "[phase2-t0-02] Other"},
    )

    assert joplin_api.get_task_note("n1", "phase2-t0-01") is None
