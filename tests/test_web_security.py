from __future__ import annotations

from fastapi import Depends, FastAPI, Request, Response
from fastapi.testclient import TestClient


def _security_app():
    from study_trace.web_api.config import WebSettings
    from study_trace.web_api.errors import register_error_handlers
    from study_trace.web_api.security import (
        install_security,
        issue_browser_session,
        require_mutation,
    )

    settings = WebSettings(enforce_loopback=False)
    app = FastAPI()
    register_error_handlers(app)
    install_security(app, settings)

    @app.get("/api/v1/session")
    def create_session(request: Request, response: Response):
        return issue_browser_session(request, response)

    @app.post("/api/v1/test-write", status_code=204, dependencies=[Depends(require_mutation)])
    def test_write():
        return Response(status_code=204)

    return app, settings


def test_default_settings_are_loopback_only():
    from study_trace.web_api.config import WebSettings

    settings = WebSettings.from_env({})

    assert settings.host == "127.0.0.1"
    assert settings.port == 5280
    assert settings.environment == "production"
    assert settings.origin == "http://127.0.0.1:5280"
    assert settings.allowed_origins == ("http://127.0.0.1:5280",)


def test_development_settings_allow_only_the_fixed_vite_origin():
    from study_trace.web_api.config import WebSettings

    settings = WebSettings.from_env(
        {"STUDY_TRACE_ENV": "development", "STUDY_TRACE_PORT": "5290"}
    )

    assert settings.port == 5290
    assert settings.allowed_origins == (
        "http://127.0.0.1:5290",
        "http://127.0.0.1:5173",
    )


def test_session_cookie_is_http_only_and_same_site_strict():
    app, settings = _security_app()

    with TestClient(app, base_url=settings.origin) as client:
        response = client.get("/api/v1/session")

    assert response.status_code == 200
    assert len(response.json()["csrfToken"]) >= 32
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    assert "path=/" in cookie


def test_tabs_reuse_one_random_session_for_the_server_process():
    from study_trace.web_api.security import SessionStore

    store = SessionStore()
    first = store.issue()
    second = store.issue()

    assert second == first
    assert store.get(first.session_id) == first


def test_mutation_requires_session_origin_and_csrf():
    app, settings = _security_app()

    with TestClient(app, base_url=settings.origin) as no_session:
        response = no_session.post("/api/v1/test-write")
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "session_required"

    with TestClient(app, base_url=settings.origin) as client:
        session = client.get("/api/v1/session").json()

        missing_origin = client.post("/api/v1/test-write")
        assert missing_origin.status_code == 403
        assert missing_origin.json()["error"]["code"] == "origin_denied"

        missing_csrf = client.post(
            "/api/v1/test-write",
            headers={"Origin": settings.origin},
        )
        assert missing_csrf.status_code == 403
        assert missing_csrf.json()["error"]["code"] == "csrf_invalid"

        wrong_origin = client.post(
            "/api/v1/test-write",
            headers={
                "Origin": "https://example.test",
                "X-CSRF-Token": session["csrfToken"],
            },
        )
        assert wrong_origin.status_code == 403
        assert wrong_origin.json()["error"]["code"] == "origin_denied"

        accepted = client.post(
            "/api/v1/test-write",
            headers={
                "Origin": settings.origin,
                "X-CSRF-Token": session["csrfToken"],
            },
        )
        assert accepted.status_code == 204


def test_unexpected_host_is_rejected_before_route_dispatch():
    app, _settings = _security_app()

    with TestClient(app, base_url="http://localhost:5280") as client:
        response = client.get("/api/v1/session")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "host_denied"
