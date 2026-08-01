from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


class _IdentityHandler(BaseHTTPRequestHandler):
    payload = {"application": "study_trace", "apiVersion": "v1"}

    def do_GET(self):
        body = json.dumps(self.payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format, *_args):
        return


def _serve(payload):
    handler = type("Handler", (_IdentityHandler,), {"payload": payload})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_port}"


def test_probe_existing_instance_accepts_only_compatible_identity():
    from study_trace.web_launcher import probe_existing_instance

    compatible, compatible_url = _serve(
        {"application": "study_trace", "apiVersion": "v1"}
    )
    unrelated, unrelated_url = _serve({"application": "other", "apiVersion": "v1"})
    try:
        assert probe_existing_instance(compatible_url) is True
        assert probe_existing_instance(unrelated_url) is False
    finally:
        compatible.shutdown()
        compatible.server_close()
        unrelated.shutdown()
        unrelated.server_close()


def test_cli_exposes_explicit_web_and_desktop_commands(monkeypatch):
    from study_trace import web_launcher
    from study_trace import __main__ as cli

    calls = []
    monkeypatch.setattr(web_launcher, "run_web", lambda *, open_browser: calls.append(open_browser))
    monkeypatch.setattr(cli, "_run_gui", lambda: calls.append("desktop"))

    cli.main(["web", "--no-open"])
    cli.main(["desktop"])

    assert calls == [False, "desktop"]


def test_cli_defaults_to_web_and_keeps_desktop_explicit(monkeypatch):
    from study_trace import web_launcher
    from study_trace import __main__ as cli

    calls = []
    monkeypatch.setattr(
        web_launcher,
        "run_web",
        lambda *, open_browser: calls.append(("web", open_browser)),
    )
    monkeypatch.setattr(cli, "_run_gui", lambda: calls.append(("desktop", True)))

    cli.main([])

    assert calls == [("web", True)]


def test_launcher_registers_only_a_server_it_starts(monkeypatch):
    from study_trace import web_launcher

    events = []
    monkeypatch.setattr(web_launcher, "probe_existing_instance", lambda _origin: False)
    monkeypatch.setattr(web_launcher, "_port_is_open", lambda _settings: False)
    monkeypatch.setattr(web_launcher, "create_app", lambda _settings: "app")
    monkeypatch.setattr(
        web_launcher.web_process,
        "register_current_server",
        lambda _settings: _RecordingContext(events),
    )
    monkeypatch.setattr(
        web_launcher.uvicorn,
        "run",
        lambda app, **kwargs: events.append(("run", app, kwargs["port"])),
    )

    web_launcher.run_web(open_browser=False)

    assert events == ["registered", ("run", "app", 5280), "cleared"]


def test_launcher_reuses_compatible_instance_without_starting_uvicorn(monkeypatch):
    from study_trace import web_launcher

    events = []
    monkeypatch.setattr(web_launcher, "probe_existing_instance", lambda _origin: True)
    monkeypatch.setattr(
        web_launcher,
        "_port_is_open",
        lambda _settings: pytest.fail("port check must not run for a compatible instance"),
    )
    monkeypatch.setattr(
        web_launcher.uvicorn,
        "run",
        lambda *_args, **_kwargs: pytest.fail("Uvicorn must not start"),
    )
    monkeypatch.setattr(
        web_launcher.webbrowser,
        "open",
        lambda origin: events.append(("opened", origin)),
    )

    web_launcher.run_web(open_browser=True)

    assert events == [("opened", "http://127.0.0.1:5280")]


def test_launcher_rejects_unrelated_port_occupant_without_switching_ports(monkeypatch):
    from study_trace import web_launcher

    monkeypatch.setattr(web_launcher, "probe_existing_instance", lambda _origin: False)
    monkeypatch.setattr(web_launcher, "_port_is_open", lambda _settings: True)
    monkeypatch.setattr(
        web_launcher.uvicorn,
        "run",
        lambda *_args, **_kwargs: pytest.fail("Uvicorn must not start"),
    )

    with pytest.raises(web_launcher.WebPortError, match="端口 5280 已被其他程序占用"):
        web_launcher.run_web(open_browser=False)


class _RecordingContext:
    def __init__(self, events):
        self.events = events

    def __enter__(self):
        self.events.append("registered")

    def __exit__(self, *_args):
        self.events.append("cleared")
