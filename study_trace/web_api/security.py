"""Loopback, browser-session, Origin, and CSRF protection."""

from __future__ import annotations

import hmac
import ipaddress
import secrets
import threading
from dataclasses import dataclass

from fastapi import Depends, FastAPI, Request, Response

from study_trace.web_api.config import WebSettings
from study_trace.web_api.errors import ApiError, api_error_response


SESSION_COOKIE = "study_trace_session"
CSRF_HEADER = "X-CSRF-Token"


@dataclass(frozen=True, slots=True)
class SessionCredentials:
    session_id: str
    csrf_token: str


class SessionStore:
    def __init__(self):
        self._credentials: SessionCredentials | None = None
        self._lock = threading.Lock()

    def issue(self) -> SessionCredentials:
        with self._lock:
            if self._credentials is None:
                self._credentials = SessionCredentials(
                    session_id=secrets.token_urlsafe(32),
                    csrf_token=secrets.token_urlsafe(32),
                )
            return self._credentials

    def get(self, session_id: str | None) -> SessionCredentials | None:
        if not session_id:
            return None
        with self._lock:
            if self._credentials and hmac.compare_digest(
                self._credentials.session_id, session_id
            ):
                return self._credentials
            return None


def _client_is_loopback(request: Request) -> bool:
    if request.client is None:
        return False
    try:
        return ipaddress.ip_address(request.client.host).is_loopback
    except ValueError:
        return False


def _host_without_port(request: Request) -> str:
    host = request.headers.get("host", "")
    return host.rsplit(":", 1)[0].strip("[]").lower()


def install_security(
    app: FastAPI,
    settings: WebSettings,
    *,
    session_store: SessionStore | None = None,
) -> SessionStore:
    store = session_store or SessionStore()
    app.state.web_settings = settings
    app.state.session_store = store

    @app.middleware("http")
    async def enforce_local_request(request: Request, call_next):
        if _host_without_port(request) != settings.host:
            return api_error_response(
                request,
                ApiError(
                    code="host_denied",
                    message="Host 不在本机服务白名单中",
                    status_code=403,
                ),
            )
        if settings.enforce_loopback and not _client_is_loopback(request):
            return api_error_response(
                request,
                ApiError(
                    code="client_denied",
                    message="服务只接受本机连接",
                    status_code=403,
                ),
            )
        return await call_next(request)

    return store


def issue_browser_session(request: Request, response: Response) -> dict[str, str]:
    store: SessionStore = request.app.state.session_store
    credentials = store.get(request.cookies.get(SESSION_COOKIE)) or store.issue()
    response.set_cookie(
        SESSION_COOKIE,
        credentials.session_id,
        httponly=True,
        secure=False,
        samesite="strict",
        path="/",
    )
    return {"csrfToken": credentials.csrf_token}


def require_session(request: Request) -> SessionCredentials:
    store: SessionStore = request.app.state.session_store
    credentials = store.get(request.cookies.get(SESSION_COOKIE))
    if credentials is None:
        raise ApiError(
            code="session_required",
            message="浏览器会话不存在或已失效",
            status_code=403,
        )
    return credentials


def require_mutation(
    request: Request,
    credentials: SessionCredentials = Depends(require_session),
) -> SessionCredentials:
    settings: WebSettings = request.app.state.web_settings
    if request.headers.get("origin") not in settings.allowed_origins:
        raise ApiError(
            code="origin_denied",
            message="请求来源不在允许范围内",
            status_code=403,
        )
    provided = request.headers.get(CSRF_HEADER, "")
    if not provided or not hmac.compare_digest(provided, credentials.csrf_token):
        raise ApiError(
            code="csrf_invalid",
            message="CSRF 校验失败",
            status_code=403,
        )
    return credentials
