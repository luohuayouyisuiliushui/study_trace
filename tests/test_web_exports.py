from __future__ import annotations

from fastapi.testclient import TestClient

from study_trace import storage


def _client():
    from study_trace.web_api.app import create_app
    from study_trace.web_api.config import WebSettings

    settings = WebSettings(enforce_loopback=False)
    return TestClient(create_app(settings), base_url=settings.origin)


def test_export_history_and_download_are_scoped_to_export_directory():
    exports = storage.get_data_dir() / "exports"
    exports.mkdir(parents=True)
    report = exports / "study_report.md"
    report.write_text("# isolated report\n", encoding="utf-8")

    with _client() as client:
        client.get("/api/v1/session")
        history = client.get("/api/v1/exports")
        downloaded = client.get("/api/v1/exports/study_report.md")

    assert history.status_code == 200
    assert history.json() == {
        "exports": [
            {
                "name": "study_report.md",
                "kind": "markdown",
                "size": report.stat().st_size,
            }
        ]
    }
    assert str(exports) not in history.text
    assert downloaded.status_code == 200
    assert downloaded.content == report.read_bytes()
    assert "attachment" in downloaded.headers["content-disposition"]


def test_export_download_rejects_unknown_extensions_and_non_files():
    exports = storage.get_data_dir() / "exports"
    exports.mkdir(parents=True)
    (exports / "secret.txt").write_text("no", encoding="utf-8")

    with _client() as client:
        client.get("/api/v1/session")
        wrong_extension = client.get("/api/v1/exports/secret.txt")
        missing = client.get("/api/v1/exports/missing.md")

    assert wrong_extension.status_code == 404
    assert missing.status_code == 404


def test_web_export_creators_do_not_expose_server_paths(monkeypatch):
    from study_trace.web_api.app import create_app
    from study_trace.web_api.config import WebSettings
    from study_trace.web_api.routes import analysis, plan, records

    exports = storage.get_data_dir() / "exports"
    exports.mkdir(parents=True)
    report = exports / "study_report.md"
    report.write_text("# report", encoding="utf-8")
    plan_markdown = exports / "plan.md"
    plan_markdown.write_text("# plan", encoding="utf-8")
    csv = exports / "records.csv"
    csv.write_text("date", encoding="utf-8")
    monkeypatch.setattr(analysis.service, "report", lambda: ("# report", report))
    monkeypatch.setattr(plan.service, "plan_export", lambda: ("# plan", plan_markdown))
    monkeypatch.setattr(records.service, "export_csv", lambda: ("date", csv))
    settings = WebSettings(enforce_loopback=False)

    with TestClient(create_app(settings), base_url=settings.origin) as client:
        session = client.get("/api/v1/session").json()
        headers = {"Origin": settings.origin, "X-CSRF-Token": session["csrfToken"]}
        responses = [
            client.post("/api/v1/analysis/report", headers=headers),
            client.post("/api/v1/plan/export", headers=headers),
            client.post("/api/v1/records/export", headers=headers),
        ]

    for response in responses:
        assert response.status_code == 200
        assert set(response.json()) == {"download"}
        assert str(exports) not in response.text
