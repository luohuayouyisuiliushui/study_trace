from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_api_error_uses_stable_envelope_and_request_id():
    from study_trace.web_api.errors import ApiError, register_error_handlers

    app = FastAPI()
    register_error_handlers(app)

    @app.get("/failure")
    def failure():
        raise ApiError(
            code="contract_failed",
            message="闭环条件不满足",
            status_code=422,
            details={"field": "evidence"},
        )

    with TestClient(app) as client:
        response = client.get("/failure", headers={"X-Request-ID": "caller-value"})

    assert response.status_code == 422
    assert response.headers["X-Request-ID"] != "caller-value"
    assert response.json() == {
        "error": {
            "code": "contract_failed",
            "message": "闭环条件不满足",
            "details": {"field": "evidence"},
            "requestId": response.headers["X-Request-ID"],
        }
    }


def test_state_conflict_maps_to_409_without_stack_trace():
    from study_trace.web_api.errors import register_error_handlers
    from study_trace.web_api.etag import StateConflict

    app = FastAPI()
    register_error_handlers(app)

    @app.post("/conflict")
    def conflict():
        raise StateConflict('"current"')

    with TestClient(app) as client:
        response = client.post("/conflict")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "state_conflict"
    assert response.json()["error"]["details"] == {"currentEtag": '"current"'}
    assert "traceback" not in response.text.lower()


def test_session_response_serializes_camel_case():
    from study_trace.web_api.schemas import SessionResponse

    response = SessionResponse(csrf_token="token")

    assert response.model_dump(by_alias=True) == {"csrfToken": "token"}
