from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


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
