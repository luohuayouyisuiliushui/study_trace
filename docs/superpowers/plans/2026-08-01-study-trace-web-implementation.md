# study_trace Web Application Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver the approved local FastAPI and React application on `127.0.0.1:5280`, with complete CLI feature parity and no weakening of study_trace authority contracts.

**Architecture:** CLI, Tkinter, and FastAPI call focused Python application services; no HTTP route shells out to the CLI. FastAPI owns local security, optimistic concurrency, and static React delivery, while existing domain modules and local JSON files remain authoritative.

**Tech Stack:** Python 3.10+, FastAPI, Uvicorn, Pydantic 2, React 19, Vite 8, Tailwind CSS 4, Lucide React, pytest, Vitest, Testing Library, Playwright.

## Global Constraints

- Work from `C:\.a\study_trace`; do not use Reasonix.
- Keep theory and practice state independent.
- Select only the first unclosed checkpoint; no endpoint accepts a later checkpoint as authority.
- Keep `study_trace` timer time authoritative and never add study-assistant theory time.
- Preserve explicit confirmation for main records, Joplin append, migration, corrections, revocations, and phase effects.
- Accept Green only from nonempty allowlisted evidence files under `C:\VMs\Shared\work`.
- Bind Web only to `127.0.0.1`; default port is exactly `5280`.
- Browser code never receives API keys or Joplin tokens and never gets arbitrary local file access.
- Tests must isolate `STUDY_TRACE_DATA_DIR`, drafts, logs, exports, integrations, and browser state.
- Preserve the current green baseline: 411 pytest tests, compileall, 37 raw integration assertions, and the isolated smoke loop.
- Do not stage unrelated pre-existing worktree changes. Inspect `git diff --cached` before every commit.

---

## File Structure

### Python application and transport

- `requirements.txt`: FastAPI, Uvicorn, and Pydantic runtime pins.
- `requirements-dev.txt`: existing pytest/freezegun pins plus HTTPX2 for FastAPI tests.
- `study_trace/application/daily.py`: current-plan and local-action use cases.
- `study_trace/application/timer.py`: current-checkpoint timer use cases.
- `study_trace/application/records.py`: ordinary records, corrections, and revocations.
- `study_trace/application/analysis.py`: structured analysis/report/export use cases.
- `study_trace/application/maintenance.py`: validation, plan checks, and migration.
- `study_trace/application/integrations.py`: sanitized external-service health.
- `study_trace/web_api/app.py`: FastAPI composition and static delivery.
- `study_trace/web_api/config.py`: loopback host, port, environment, and asset settings.
- `study_trace/web_api/security.py`: session cookie, CSRF, Host, Origin, and loopback checks.
- `study_trace/web_api/errors.py`: stable API error envelope and exception handlers.
- `study_trace/web_api/etag.py`: canonical file-backed ETags and If-Match checks.
- `study_trace/web_api/schemas.py`: Pydantic request models.
- `study_trace/web_api/routes/*.py`: thin resource routers.
- `study_trace/web_launcher.py`: compatible-instance probing, Uvicorn launch, browser opening, and shutdown.
- `study_trace/__main__.py`: `web` and `desktop` dispatch, with default switch only after acceptance.

### Frontend

- `web/package.json`, `web/package-lock.json`, `web/vite.config.js`: frontend toolchain and API proxy.
- `web/src/api/`: typed request, session, CSRF, ETag, and error handling.
- `web/src/app/`: router, shell, navigation, timer bar, query lifecycle, and status state.
- `web/src/features/today/`: execution card, evidence editor, verification, and closeout.
- `web/src/features/records/`: log, guided checkin, history, corrections, revocations, and CSV export.
- `web/src/features/analysis/`: overview, weekly, monthly, trends, summary, and reports.
- `web/src/features/plan/`: syllabus, plan, mirror check, plan export, and reviews.
- `web/src/features/tools/`: validate, migrate, health, and diagnostics.
- `web/e2e/`: isolated full-stack Playwright tests.

### Operations

- `windows-setup.cmd`, `windows-start.cmd`, `windows-stop.cmd`, `desktop.bat`: Windows lifecycle.
- `daily_checkin.bat`: final Web launcher.
- `tests/web_fakes.py`: isolated study-assistant, AI, and Joplin fakes.

---

### Task 1: Runtime Dependencies and Daily/Timer Application Services

**Files:**
- Create: `requirements.txt`
- Modify: `requirements-dev.txt`
- Create: `study_trace/application/__init__.py`
- Create: `study_trace/application/daily.py`
- Create: `study_trace/application/timer.py`
- Create: `tests/test_application_daily.py`
- Create: `tests/test_application_timer.py`

**Interfaces:**
- Produces: `get_daily_plan(...) -> dict`
- Produces: `require_current_card(plan: dict) -> dict`
- Produces: `start_current_timer(...) -> dict`, `pause_timer() -> dict`, `resume_timer() -> dict`, `stop_timer() -> dict`, and `get_timer_status() -> dict`
- Consumes: existing `daily_plan.build_daily_plan` and `session_timer` functions

- [ ] **Step 1: Add failing application-service tests**

```python
def test_start_current_timer_derives_task_and_checkpoint(monkeypatch):
    plan = {
        "state": "ready",
        "cards": [{"id": "task-1", "current_checkpoint": {"id": "cp-1"}}],
    }
    called = {}
    monkeypatch.setattr("study_trace.application.timer.get_daily_plan", lambda **_: plan)
    monkeypatch.setattr(
        "study_trace.application.timer.session_timer.start",
        lambda task_id, checkpoint_id, stop_at=None: called.update(
            task_id=task_id, checkpoint_id=checkpoint_id, stop_at=stop_at
        ) or {"state": "running"},
    )

    assert start_current_timer(stop_at="22:10") == {"state": "running"}
    assert called == {"task_id": "task-1", "checkpoint_id": "cp-1", "stop_at": "22:10"}
```

- [ ] **Step 2: Run the focused tests and verify missing-module failures**

Run: `python -m pytest -q tests/test_application_daily.py tests/test_application_timer.py`

Expected: FAIL during import because `study_trace.application` does not exist.

- [ ] **Step 3: Add pinned dependencies and minimal services**

```text
# requirements.txt
fastapi>=0.116,<1
pydantic>=2.11,<3
uvicorn>=0.35,<1
```

```python
# study_trace/application/daily.py
from study_trace.daily_plan import DailyPlanError, build_daily_plan

def get_daily_plan(**kwargs) -> dict:
    return build_daily_plan(**kwargs)

def require_current_card(plan: dict) -> dict:
    cards = plan.get("cards") or []
    if plan.get("state") != "ready" or not cards:
        raise DailyPlanError(plan.get("message") or "当前没有可执行检查点")
    return cards[0]
```

```python
# study_trace/application/timer.py
from study_trace import session_timer
from study_trace.application.daily import get_daily_plan, require_current_card

def start_current_timer(*, stop_at: str | None = None, **plan_kwargs) -> dict:
    plan = get_daily_plan(stop_at=stop_at, **plan_kwargs)
    card = require_current_card(plan)
    return session_timer.start(
        card["id"], card["current_checkpoint"]["id"], stop_at=stop_at
    )

def pause_timer() -> dict:
    return session_timer.pause()

def resume_timer() -> dict:
    return session_timer.resume()

def stop_timer() -> dict:
    return session_timer.stop()

def get_timer_status() -> dict:
    return session_timer.status()
```

- [ ] **Step 4: Install dependencies and run focused plus baseline tests**

Run: `python -m pip install -r requirements.txt -r requirements-dev.txt`

Expected: exit 0.

Run: `python -m pytest -q tests/test_application_daily.py tests/test_application_timer.py tests/test_daily_plan.py tests/test_session_timer.py`

Expected: PASS.

- [ ] **Step 5: Commit only Task 1 files**

```powershell
git add requirements.txt requirements-dev.txt study_trace/application tests/test_application_daily.py tests/test_application_timer.py
git diff --cached --name-only
git commit -m "feat: add shared daily and timer services"
```

### Task 2: Locked Timer Persistence and Canonical ETags

**Files:**
- Modify: `study_trace/session_timer.py`
- Create: `study_trace/web_api/__init__.py`
- Create: `study_trace/web_api/etag.py`
- Modify: `tests/test_session_timer.py`
- Create: `tests/test_web_etag.py`

**Interfaces:**
- Produces: `resource_etag(*paths: Path) -> str`
- Produces: `require_if_match(provided: str | None, current: str) -> None`
- Consumes: `storage._acquire_write_lock()` and `storage._release_write_lock()`

- [ ] **Step 1: Add failures for concurrent timer mutation and stable ETags**

```python
def test_resource_etag_changes_only_when_file_content_changes(tmp_path):
    path = tmp_path / "state.json"
    path.write_text('{"version": 1}', encoding="utf-8")
    first = resource_etag(path)
    path.touch()
    assert resource_etag(path) == first
    path.write_text('{"version": 2}', encoding="utf-8")
    assert resource_etag(path) != first
```

Add a timer test that pauses from two threads and proves exactly one transition
succeeds while the other receives `TimerError` from the latest locked state.

- [ ] **Step 2: Run and verify failures**

Run: `python -m pytest -q tests/test_session_timer.py tests/test_web_etag.py`

Expected: FAIL because timer read-modify-write is not locked and ETag helpers do not exist.

- [ ] **Step 3: Lock complete timer transitions and add SHA-256 ETags**

Each timer mutation must acquire the shared storage lock, reload state after the
lock, validate the transition, write, and release in `finally`. Hash file bytes
with SHA-256 and quote the digest as an HTTP ETag. `require_if_match` raises a
typed `StateConflict` when the header is absent or stale.

- [ ] **Step 4: Run timer, storage, and ETag tests**

Run: `python -m pytest -q tests/test_storage.py tests/test_session_timer.py tests/test_web_etag.py`

Expected: PASS.

- [ ] **Step 5: Commit Task 2**

```powershell
git add study_trace/session_timer.py study_trace/web_api tests/test_session_timer.py tests/test_web_etag.py
git diff --cached --check
git commit -m "feat: serialize timer state mutations"
```

### Task 3: FastAPI Configuration, Session Security, and Error Contract

**Files:**
- Create: `study_trace/web_api/config.py`
- Create: `study_trace/web_api/security.py`
- Create: `study_trace/web_api/errors.py`
- Create: `study_trace/web_api/schemas.py`
- Create: `tests/test_web_security.py`
- Create: `tests/test_web_errors.py`

**Interfaces:**
- Produces: `WebSettings(host="127.0.0.1", port=5280, environment="production")`
- Produces: `SessionStore.issue() -> SessionCredentials`
- Produces: `require_session(request)`, `require_mutation(request)` dependencies
- Produces: `ApiError(code, message, status_code, details=None)`

- [ ] **Step 1: Test loopback defaults and mutation protection**

```python
def test_default_settings_are_loopback_only():
    settings = WebSettings.from_env({})
    assert settings.host == "127.0.0.1"
    assert settings.port == 5280
    assert settings.environment == "production"

def test_write_requires_cookie_origin_and_csrf(client):
    session = client.get("/api/v1/session")
    token = session.json()["csrfToken"]
    assert client.post("/api/v1/test-write").status_code == 403
    assert client.post(
        "/api/v1/test-write",
        headers={"Origin": "http://127.0.0.1:5280", "X-CSRF-Token": token},
    ).status_code == 204
```

- [ ] **Step 2: Run and verify failures**

Run: `python -m pytest -q tests/test_web_security.py tests/test_web_errors.py`

Expected: FAIL because the security and error modules do not exist.

- [ ] **Step 3: Implement in-memory sessions and stable errors**

Use `secrets.token_urlsafe(32)` for session IDs and CSRF tokens. Set the session
cookie `HttpOnly`, `SameSite=strict`, and `Secure=false` because the service is
loopback HTTP. Accept only exact configured Origin for mutations. Production
rejects non-loopback clients, unexpected Host, and OpenAPI routes. Test app
construction explicitly permits `testclient` and disables loopback enforcement.

- [ ] **Step 4: Run focused security tests**

Run: `python -m pytest -q tests/test_web_security.py tests/test_web_errors.py`

Expected: PASS with no token present in response logs or error details.

- [ ] **Step 5: Commit Task 3**

```powershell
git add study_trace/web_api tests/test_web_security.py tests/test_web_errors.py
git diff --cached --check
git commit -m "feat: secure the local web API"
```

### Task 4: Identity, Daily Plan, Timer API, and Explicit Web Launcher

**Files:**
- Create: `study_trace/web_api/app.py`
- Create: `study_trace/web_api/routes/__init__.py`
- Create: `study_trace/web_api/routes/system.py`
- Create: `study_trace/web_api/routes/daily.py`
- Create: `study_trace/web_api/routes/timer.py`
- Create: `study_trace/web_launcher.py`
- Modify: `study_trace/__main__.py`
- Create: `tests/test_web_daily.py`
- Create: `tests/test_web_timer.py`
- Create: `tests/test_web_launcher.py`

**Interfaces:**
- Produces: `create_app(settings: WebSettings | None = None, *, testing=False) -> FastAPI`
- Produces: `probe_existing_instance(base_url: str) -> bool`
- Produces: `run_web(*, open_browser=True) -> None`

- [ ] **Step 1: Test identity, plan, timer, conflicts, and launcher probing**

```python
def test_identity_is_versioned(client):
    body = client.get("/api/v1/identity").json()
    assert body == {"application": "study_trace", "apiVersion": "v1"}

def test_timer_start_uses_current_card(client, session_headers):
    plan = client.get("/api/v1/daily-plan")
    response = client.post(
        "/api/v1/timer/start",
        headers={**session_headers, "If-Match": plan.headers["etag"]},
        json={"stopAt": "22:10"},
    )
    assert response.status_code == 200
    assert response.json()["checkpoint_id"] == "phase2-t0-01-cp01"
```

- [ ] **Step 2: Run and verify route failures**

Run: `python -m pytest -q tests/test_web_daily.py tests/test_web_timer.py tests/test_web_launcher.py`

Expected: FAIL because app composition, routes, and launcher do not exist.

- [ ] **Step 3: Implement thin routes and launcher**

Daily GET returns a plan ETag. Timer GET returns a file-backed timer ETag.
Mutation routes require session security and `If-Match`, call application
services, and return the new timer ETag. Identity probing reuses only exact
`application=study_trace` and `apiVersion=v1` responses. Add explicit `web` and
`desktop` CLI commands but keep no-argument Tkinter behavior until Task 10.

- [ ] **Step 4: Run route, CLI, and current baseline tests**

Run: `python -m pytest -q tests/test_web_daily.py tests/test_web_timer.py tests/test_web_launcher.py tests/test_v2_changes.py`

Expected: PASS.

- [ ] **Step 5: Commit only Task 4 hunks**

Stage new files normally. Because `study_trace/__main__.py` has pre-existing
worktree changes, stage only the Task 4 patch and verify the cached diff does
not include unrelated changes before committing.

### Task 5: Evidence Editing and Closeout API

**Files:**
- Create: `study_trace/application/closeout.py`
- Create: `study_trace/web_api/routes/evidence.py`
- Create: `study_trace/web_api/routes/closeout.py`
- Extend: `study_trace/web_api/schemas.py`
- Create: `tests/test_application_closeout.py`
- Create: `tests/test_web_evidence.py`
- Create: `tests/test_web_closeout.py`

**Interfaces:**
- Produces: `read_current_evidence()`, `write_current_evidence(text, if_match)`
- Produces: `verify_current_checkpoint() -> dict`
- Produces: `prepare_current_closeout(use_ai: bool) -> dict`
- Produces: `confirm_current_closeout(draft_id, answers, confirmed) -> dict`

- [ ] **Step 1: Test path confinement and full confirmation contract**

Tests must reject `..`, absolute paths outside the workspace, source files,
empty evidence, timer mismatch, unstopped timer, missing theory pass, stale
drafts, and absent explicit confirmation. A passing case must append exactly
one confirmed record and advance exactly one checkpoint.

- [ ] **Step 2: Run and verify failures**

Run: `python -m pytest -q tests/test_application_closeout.py tests/test_web_evidence.py tests/test_web_closeout.py`

Expected: FAIL because Web closeout use cases and routes do not exist.

- [ ] **Step 3: Implement evidence and closeout use cases**

Derive evidence paths exclusively from the current task graph. Evidence writes
must use UTF-8 atomic replacement under the shared lock. Confirmation reloads
plan, stopped session, Green, theory facts, and draft before calling existing
closeout domain functions. Joplin runs only after the main record is durable.

- [ ] **Step 4: Run domain, API, and smoke tests**

Run: `python -m pytest -q tests/test_green.py tests/test_closeout.py tests/test_application_closeout.py tests/test_web_evidence.py tests/test_web_closeout.py tests/test_smoke_learning_loop.py`

Expected: PASS.

- [ ] **Step 5: Commit Task 5**

```powershell
git add study_trace/application/closeout.py study_trace/web_api tests/test_application_closeout.py tests/test_web_evidence.py tests/test_web_closeout.py
git diff --cached --check
git commit -m "feat: expose the confirmed closeout workflow"
```

### Task 6: Complete CLI-Parity API and Append-Only Audit Events

**Files:**
- Create: `study_trace/application/records.py`
- Create: `study_trace/application/analysis.py`
- Create: `study_trace/application/maintenance.py`
- Create: `study_trace/application/integrations.py`
- Create: `study_trace/audit_events.py`
- Modify: `study_trace/execution.py`
- Modify: `study_trace/learning_progress.py`
- Modify: `study_trace/plan_progress.py`
- Create: `study_trace/web_api/routes/records.py`
- Create: `study_trace/web_api/routes/analysis.py`
- Create: `study_trace/web_api/routes/plan.py`
- Create: `study_trace/web_api/routes/reviews.py`
- Create: `study_trace/web_api/routes/maintenance.py`
- Create: `study_trace/web_api/routes/integrations.py`
- Create: `tests/test_audit_events.py`
- Create: `tests/test_web_cli_parity.py`
- Create: `tests/test_web_maintenance.py`

**Interfaces:**
- Produces: structured equivalents for `log`, `checkin`, `overview`, `weekly`,
  `monthly`, `trends`, `summary`, `syllabus`, `report`, `plan`, `plan-check`,
  `plan-export`, `export`, `review list`, `validate`, and `migrate-legacy`
- Produces: `append_correction(...)`, `append_revocation(...)`, and `effective_records(records)`

- [ ] **Step 1: Test every parity-matrix operation**

Create a parametrized test that proves each current CLI operation has an
application function and an authenticated route. Add audit tests proving field
allowlists, timer-duration immutability, repeated-revocation 409 behavior,
checkpoint reopening, and `reapproval_required` for approved phases.

- [ ] **Step 2: Run and verify failures**

Run: `python -m pytest -q tests/test_audit_events.py tests/test_web_cli_parity.py tests/test_web_maintenance.py`

Expected: FAIL because parity services and audit projections do not exist.

- [ ] **Step 3: Implement structured services and routes**

Keep formatting in CLI/frontend. Reports and exports write only beneath
`data/exports/` for Web calls. Migration requires `MIGRATE`, no active timer,
and no undiscarded closeout draft. Corrections and revocations append events;
all analysis/progress entry points consume the same effective-record projection.

- [ ] **Step 4: Run all Python tests and integrations**

Run: `python -m pytest -q`

Expected: all prior 411 tests plus new tests PASS.

Run: `python tests\check_integration_raw.py`

Expected: 37 passed, 0 failed.

- [ ] **Step 5: Commit Task 6 by reviewed hunks**

Verify that cached changes in existing dirty files contain only audit/parity
work before committing.

### Task 7: React Toolchain, API Client, and Application Shell

**Files:**
- Create: `web/package.json`, `web/package-lock.json`, `web/vite.config.js`
- Create: `web/index.html`
- Create: `web/src/main.jsx`, `web/src/styles.css`
- Create: `web/src/api/client.js`, `web/src/api/client.test.js`
- Create: `web/src/app/App.jsx`, `web/src/app/App.test.jsx`
- Create: `web/src/app/AppShell.jsx`, `web/src/app/TimerBar.jsx`

**Interfaces:**
- Produces: `api.request(path, options)` with session, CSRF, ETag, and `ApiError`
- Produces: routes for Today, Records, Analysis, Plan, and Tools

- [ ] **Step 1: Scaffold locked dependencies and failing UI/client tests**

Dependencies must match the approved stack. Tests must prove session bootstrap,
CSRF on mutations, ETag forwarding, 409 callbacks, fixed navigation, timer-bar
layout stability, and narrow-width navigation collapse.

- [ ] **Step 2: Run and verify failures**

Run: `npm run test --prefix web`

Expected: FAIL because the client and shell are not implemented.

- [ ] **Step 3: Implement the quiet operational shell**

Use neutral surfaces, green/amber/red status colors, blue links/current nav,
8px-or-less radii, Lucide icons, stable control sizes, and no hero or nested
cards. The shell displays explicit loading, degraded, conflict, and empty states.

- [ ] **Step 4: Run lint, tests, and build**

Run: `npm run lint --prefix web`

Expected: PASS.

Run: `npm run test --prefix web`

Expected: PASS.

Run: `npm run build --prefix web`

Expected: PASS and create `web/dist/` without tracking it.

- [ ] **Step 5: Commit Task 7**

```powershell
git add web/package.json web/package-lock.json web/vite.config.js web/index.html web/src
git diff --cached --check
git commit -m "feat: add the study trace web shell"
```

### Task 8: Today Workspace and Complete Daily Loop

**Files:**
- Create: `web/src/features/today/TodayPage.jsx`
- Create: `web/src/features/today/ExecutionCard.jsx`
- Create: `web/src/features/today/EvidenceEditor.jsx`
- Create: `web/src/features/today/CloseoutPanel.jsx`
- Create: colocated `*.test.jsx` files

**Interfaces:**
- Consumes: Task 4 and Task 5 API routes
- Produces: complete current-checkpoint execution, timer, evidence, and closeout UI

- [ ] **Step 1: Add failing interaction tests**

Cover start/pause/resume/stop, page reload recovery, stop-at reminder, Green
missing/pass states, AI/local draft selection, explicit confirmation, Joplin
failure warning, stale draft, and adjacent-checkpoint refresh.

- [ ] **Step 2: Run and verify failures**

Run: `npm run test --prefix web -- --run src/features/today`

Expected: FAIL because Today components do not exist.

- [ ] **Step 3: Implement Today as a stable two-column work surface**

The browser never submits checkpoint authority, duration, or arbitrary paths.
Use local one-second timer display plus five-second reconciliation. Stack the
two columns at narrow widths and keep all controls reachable without overlap.

- [ ] **Step 4: Run frontend tests and production build**

Run: `npm run test --prefix web`

Expected: PASS.

Run: `npm run build --prefix web`

Expected: PASS.

- [ ] **Step 5: Commit Task 8**

```powershell
git add web/src/features/today web/src/app
git commit -m "feat: add the web daily closure workspace"
```

### Task 9: Records, Analysis, Plan, Reviews, and Tools Pages

**Files:**
- Create: `web/src/features/records/*`
- Create: `web/src/features/analysis/*`
- Create: `web/src/features/plan/*`
- Create: `web/src/features/tools/*`
- Create: colocated `*.test.jsx` files

**Interfaces:**
- Consumes: Task 6 parity routes
- Produces: visible Web workflow for every CLI parity-matrix row

- [ ] **Step 1: Add failing page and parity tests**

Test ordinary log/checkin isolation from phase-two authority, append-only
history, corrections, typed revocation, all analysis views, report/download,
syllabus/plan/check/export, reviews, validation, migration preflight, typed
`MIGRATE`, health, and sanitized diagnostics.

- [ ] **Step 2: Run and verify failures**

Run: `npm run test --prefix web -- --run src/features`

Expected: FAIL for missing pages.

- [ ] **Step 3: Implement all feature pages**

Use the shared API client and explicit operation states. Dangerous controls are
red, separated, and require the approved typed confirmations. Do not expose
arbitrary server paths or credential-editing controls.

- [ ] **Step 4: Run complete frontend verification**

Run: `npm run lint --prefix web`

Expected: PASS.

Run: `npm run test --prefix web`

Expected: PASS.

Run: `npm run build --prefix web`

Expected: PASS.

- [ ] **Step 5: Commit Task 9**

```powershell
git add web/src/features web/src/app
git commit -m "feat: cover study trace operations in web"
```

### Task 10: Windows Lifecycle, Default Entry, Playwright, and Final Acceptance

**Files:**
- Create: `windows-setup.cmd`, `windows-start.cmd`, `windows-stop.cmd`, `desktop.bat`
- Modify: `daily_checkin.bat`
- Modify: `study_trace/__main__.py`
- Create: `web/playwright.config.js`
- Create: `web/e2e/daily-loop.spec.js`
- Create: `web/e2e/parity.spec.js`
- Create: `web/e2e/security-and-conflict.spec.js`
- Modify: `README.md`, `USAGE.md`, `AGENTS.md`

**Interfaces:**
- Produces: final no-argument Web entry, one-click Windows lifecycle, and full-stack acceptance suite

- [ ] **Step 1: Add failing launcher and end-to-end acceptance tests**

Tests must start an isolated server/data root, verify port 5280 identity reuse,
reject unrelated port occupants, exercise the complete daily loop, cover every
navigation area, prove external degradation, verify multi-tab 409 recovery, and
capture desktop plus narrow screenshots.

- [ ] **Step 2: Implement scripts and final default switch**

`python -m study_trace` and `daily_checkin.bat` start Web. `desktop` and
`desktop.bat` retain Tkinter. Setup installs/builds; start never silently runs
Vite; stop terminates only a verified study_trace Web process and leaves timer
state unchanged. `web/dist/` remains ignored.

- [ ] **Step 3: Run complete Python verification**

Run: `python -m pytest -q`

Expected: PASS.

Run: `python -m compileall -q study_trace run.py`

Expected: exit 0.

Run: `python tests\check_integration_raw.py`

Expected: 37 passed, 0 failed.

Run: `python tools\smoke_learning_loop.py`

Expected: `state: pass` and exactly one checkpoint advance.

- [ ] **Step 4: Run complete frontend and browser verification**

Run: `npm run lint --prefix web`

Expected: PASS.

Run: `npm run test --prefix web`

Expected: PASS.

Run: `npm run build --prefix web`

Expected: PASS.

Run: `npm run test:e2e --prefix web`

Expected: PASS at desktop and narrow viewports with nonblank screenshots and no
overlap, overflow, live integration calls, or real-data writes.

- [ ] **Step 5: Audit every acceptance criterion and commit**

Map each of the 12 design acceptance criteria to test output or inspected
runtime evidence. Verify the cached diff excludes unrelated pre-existing edits,
then commit the lifecycle, test, and documentation changes.
