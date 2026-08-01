from __future__ import annotations

from fastapi.testclient import TestClient


def _client(monkeypatch, dist):
    from study_trace.web_api.app import create_app
    from study_trace.web_api.config import WebSettings

    monkeypatch.setenv("STUDY_TRACE_WEB_DIST", str(dist))
    settings = WebSettings(enforce_loopback=False)
    return TestClient(create_app(settings), base_url=settings.origin)


def test_production_serves_built_frontend_and_spa_routes(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text("<main>built app</main>", encoding="utf-8")
    (assets / "app.js").write_text("window.built = true", encoding="utf-8")

    with _client(monkeypatch, dist) as client:
        root = client.get("/")
        spa = client.get("/records")
        asset = client.get("/assets/app.js")
        unknown_api = client.get("/api/v1/not-a-route")

    assert root.status_code == 200
    assert root.text == "<main>built app</main>"
    assert spa.status_code == 200
    assert spa.text == root.text
    assert asset.status_code == 200
    assert asset.text == "window.built = true"
    assert unknown_api.status_code == 404
    assert "built app" not in unknown_api.text


def test_missing_frontend_build_returns_actionable_setup_message(tmp_path, monkeypatch):
    with _client(monkeypatch, tmp_path / "missing") as client:
        response = client.get("/")

    assert response.status_code == 503
    assert "windows-setup.cmd" in response.text
    assert "npm run build --prefix web" in response.text
