"""Register and safely stop the managed local Web server process."""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import os
import re
import signal
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path

from study_trace import storage
from study_trace.web_api.config import WebSettings


class WebProcessError(RuntimeError):
    """A managed process cannot be verified or stopped safely."""


def pid_file() -> Path:
    return storage.get_data_dir() / "web-server.json"


def _read_payload(path: Path) -> dict:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise WebProcessError("受管理 Web 实例文件无效") from error
    if not isinstance(payload, dict):
        raise WebProcessError("受管理 Web 实例文件无效")
    return payload


@contextlib.contextmanager
def register_current_server(settings: WebSettings) -> Iterator[None]:
    path = pid_file()
    payload = {
        "application": "study_trace",
        "apiVersion": "v1",
        "pid": os.getpid(),
        "origin": settings.origin,
        "startedAt": dt.datetime.now().astimezone().isoformat(),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    storage.atomic_write(path, json.dumps(payload, ensure_ascii=False, indent=2))
    try:
        yield
    finally:
        try:
            current = _read_payload(path)
        except WebProcessError:
            current = {}
        if current.get("pid") == payload["pid"]:
            path.unlink(missing_ok=True)


def _probe_instance(origin: str) -> bool:
    try:
        with urllib.request.urlopen(
            f"{origin.rstrip('/')}/api/v1/identity", timeout=0.75
        ) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError, urllib.error.URLError):
        return False
    return payload == {"application": "study_trace", "apiVersion": "v1"}


def _powershell(script: str) -> str:
    completed = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            script,
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=5,
    )
    return completed.stdout.strip() if completed.returncode == 0 else ""


def _inspect_command(pid: int) -> str:
    return _powershell(
        f"(Get-CimInstance Win32_Process -Filter 'ProcessId = {pid}').CommandLine"
    )


def _listener_owner(host: str, port: int) -> int | None:
    output = _powershell(
        "Get-NetTCPConnection -State Listen "
        f"-LocalAddress '{host}' -LocalPort {port} -ErrorAction SilentlyContinue "
        "| Select-Object -ExpandProperty OwningProcess -Unique"
    )
    owners = {int(line) for line in output.splitlines() if line.strip().isdigit()}
    return next(iter(owners)) if len(owners) == 1 else None


def _terminate(pid: int) -> None:
    os.kill(pid, signal.SIGTERM)


def _owned_command(command: str) -> bool:
    return bool(re.search(r"(?:^|\s)-m\s+study_trace(?:\s|$)", command, re.IGNORECASE))


def _validated_target(payload: dict) -> tuple[int, str, int]:
    if payload.get("application") != "study_trace" or payload.get("apiVersion") != "v1":
        raise WebProcessError("受管理 Web 实例身份无效")
    pid = payload.get("pid")
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        raise WebProcessError("受管理 Web 实例 PID 无效")
    origin = str(payload.get("origin") or "")
    parsed = urllib.parse.urlsplit(origin)
    if parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or parsed.port is None:
        raise WebProcessError("受管理 Web 实例地址无效")
    return pid, origin, parsed.port


def stop_managed_server(
    *,
    probe_instance: Callable[[str], bool] = _probe_instance,
    inspect_command: Callable[[int], str] = _inspect_command,
    listener_owner: Callable[[str, int], int | None] = _listener_owner,
    terminate: Callable[[int], None] = _terminate,
) -> dict:
    path = pid_file()
    if not path.is_file():
        return {"state": "not_running"}
    payload = _read_payload(path)
    pid, origin, port = _validated_target(payload)
    if not probe_instance(origin):
        raise WebProcessError("端口上的服务身份无法验证；拒绝停止进程")
    if not _owned_command(inspect_command(pid)):
        raise WebProcessError("PID 命令行不是 study_trace Web；拒绝停止进程")
    if listener_owner("127.0.0.1", port) != pid:
        raise WebProcessError("PID 不拥有已验证的监听端口；拒绝停止进程")
    try:
        terminate(pid)
    except OSError as error:
        raise WebProcessError("无法停止已验证的 study_trace Web 进程") from error
    path.unlink(missing_ok=True)
    return {"state": "stopped", "pid": pid}


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args != ["stop"]:
        print("usage: python -m study_trace.web_process stop", file=sys.stderr)
        return 2
    try:
        result = stop_managed_server()
    except WebProcessError as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        return 1
    if result["state"] == "stopped":
        print(f"study_trace Web stopped (PID {result['pid']}).")
    else:
        print("No managed study_trace Web instance is running.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
