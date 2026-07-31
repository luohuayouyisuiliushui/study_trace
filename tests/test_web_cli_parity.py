from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


PARITY = {
    "log": ("study_trace.application.records", "POST", "/api/v1/records/log"),
    "checkin": ("study_trace.application.records", "POST", "/api/v1/records/checkin"),
    "overview": ("study_trace.application.analysis", "GET", "/api/v1/analysis/overview"),
    "weekly": ("study_trace.application.analysis", "GET", "/api/v1/analysis/weekly"),
    "monthly": ("study_trace.application.analysis", "GET", "/api/v1/analysis/monthly"),
    "trends": ("study_trace.application.analysis", "GET", "/api/v1/analysis/trends"),
    "summary": ("study_trace.application.analysis", "GET", "/api/v1/analysis/summary"),
    "syllabus": ("study_trace.application.analysis", "GET", "/api/v1/analysis/syllabus"),
    "report": ("study_trace.application.analysis", "GET", "/api/v1/analysis/report"),
    "plan": ("study_trace.application.analysis", "GET", "/api/v1/plan"),
    "plan-check": ("study_trace.application.analysis", "GET", "/api/v1/plan/check"),
    "plan-export": ("study_trace.application.analysis", "GET", "/api/v1/plan/export"),
    "export": ("study_trace.application.records", "GET", "/api/v1/records/export"),
    "review list": ("study_trace.application.records", "GET", "/api/v1/reviews"),
    "validate": ("study_trace.application.maintenance", "GET", "/api/v1/maintenance/validate"),
    "migrate-legacy": ("study_trace.application.maintenance", "POST", "/api/v1/maintenance/migration"),
}


@pytest.mark.parametrize("_command,item", PARITY.items())
def test_cli_parity_operations_have_application_module_and_authenticated_route(_command, item):
    module_name, method, path = item
    __import__(module_name)
    from study_trace.web_api.app import create_app
    from study_trace.web_api.config import WebSettings

    settings = WebSettings(enforce_loopback=False)
    with TestClient(create_app(settings), base_url=settings.origin) as client:
        response = client.request(method, path)
    assert response.status_code in {403, 422, 405}
