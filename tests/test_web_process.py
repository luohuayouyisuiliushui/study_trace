from __future__ import annotations

import json

import pytest


def _write_owned_file(path, *, pid=4321, origin="http://127.0.0.1:5280"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "application": "study_trace",
                "apiVersion": "v1",
                "pid": pid,
                "origin": origin,
            }
        ),
        encoding="utf-8",
    )


def test_managed_server_registration_is_scoped(tmp_path, monkeypatch):
    from study_trace import web_process
    from study_trace.web_api.config import WebSettings

    path = tmp_path / "web-server.json"
    monkeypatch.setattr(web_process, "pid_file", lambda: path)
    monkeypatch.setattr(web_process.os, "getpid", lambda: 9876)

    with web_process.register_current_server(WebSettings()):
        payload = json.loads(path.read_text(encoding="utf-8"))
        assert payload["pid"] == 9876
        assert payload["origin"] == "http://127.0.0.1:5280"

    assert not path.exists()


@pytest.mark.parametrize(
    ("probe", "command", "owner", "message"),
    [
        (False, "python -m study_trace web --no-open", 4321, "身份"),
        (True, "python -m other_service", 4321, "命令行"),
        (True, "python -m study_trace web --no-open", 9999, "监听端口"),
    ],
)
def test_stop_refuses_unverified_process(
    tmp_path, monkeypatch, probe, command, owner, message
):
    from study_trace import web_process

    path = tmp_path / "web-server.json"
    _write_owned_file(path)
    monkeypatch.setattr(web_process, "pid_file", lambda: path)
    terminated = []

    with pytest.raises(web_process.WebProcessError, match=message):
        web_process.stop_managed_server(
            probe_instance=lambda _origin: probe,
            inspect_command=lambda _pid: command,
            listener_owner=lambda _host, _port: owner,
            terminate=lambda pid: terminated.append(pid),
        )

    assert terminated == []
    assert path.exists()


def test_stop_terminates_verified_server_without_touching_timer(tmp_path, monkeypatch):
    from study_trace import web_process

    path = tmp_path / "web-server.json"
    timer = tmp_path / "session_timer.json"
    timer.write_bytes(b'{"state":"running","elapsed_seconds":12}')
    before = timer.read_bytes()
    _write_owned_file(path)
    monkeypatch.setattr(web_process, "pid_file", lambda: path)
    terminated = []

    result = web_process.stop_managed_server(
        probe_instance=lambda _origin: True,
        inspect_command=lambda _pid: '"python.exe" -m study_trace web --no-open',
        listener_owner=lambda _host, _port: 4321,
        terminate=lambda pid: terminated.append(pid),
    )

    assert result == {"state": "stopped", "pid": 4321}
    assert terminated == [4321]
    assert not path.exists()
    assert timer.read_bytes() == before


def test_stop_reports_absent_managed_instance(tmp_path, monkeypatch):
    from study_trace import web_process

    monkeypatch.setattr(web_process, "pid_file", lambda: tmp_path / "missing.json")

    assert web_process.stop_managed_server() == {"state": "not_running"}
