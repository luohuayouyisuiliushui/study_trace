"""Start or reuse the local study_trace Web service."""

from __future__ import annotations

import json
import socket
import threading
import time
import urllib.error
import urllib.request
import webbrowser

import uvicorn

from study_trace import web_process
from study_trace.web_api.app import create_app
from study_trace.web_api.config import WebSettings


class WebPortError(RuntimeError):
    pass


def probe_existing_instance(base_url: str, *, timeout: float = 0.5) -> bool:
    url = f"{base_url.rstrip('/')}/api/v1/identity"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError, urllib.error.URLError):
        return False
    return payload == {"application": "study_trace", "apiVersion": "v1"}


def _port_is_open(settings: WebSettings) -> bool:
    try:
        with socket.create_connection((settings.host, settings.port), timeout=0.25):
            return True
    except OSError:
        return False


def _open_when_ready(origin: str) -> None:
    for _attempt in range(100):
        if probe_existing_instance(origin):
            webbrowser.open(origin)
            return
        time.sleep(0.05)


def run_web(*, open_browser: bool = True) -> None:
    settings = WebSettings.from_env()
    if probe_existing_instance(settings.origin):
        if open_browser:
            webbrowser.open(settings.origin)
        return
    if _port_is_open(settings):
        raise WebPortError(
            f"端口 {settings.port} 已被其他程序占用；不会自动切换端口"
        )
    if open_browser:
        threading.Thread(
            target=_open_when_ready,
            args=(settings.origin,),
            daemon=True,
        ).start()
    with web_process.register_current_server(settings):
        uvicorn.run(
            create_app(settings),
            host=settings.host,
            port=settings.port,
            log_level="info",
        )
