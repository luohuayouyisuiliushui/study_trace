# study_trace Web Application Design

Date: 2026-08-01
Status: Approved design

## 1. Purpose

Build an independent browser application for `study_trace` with the same level
of usability as `study-assistant`, while preserving the existing authority and
closure rules. The application runs locally, persists to the current local data
files, exposes a private FastAPI service to its own React frontend, and keeps the
CLI as a fully supported interface.

The Web application must cover every current CLI capability. It must not merge
theory and practice state, infer completion from weak evidence, or allow the
browser to bypass timer, Green evidence, or explicit-confirmation gates.

## 2. Confirmed Product Decisions

- The application is independent from `study-assistant`.
- The backend uses FastAPI and Uvicorn and calls Python business modules
  directly. It never invokes the CLI as a subprocess.
- The frontend uses React, Vite, Tailwind CSS, and Lucide icons in a standalone
  `web/` project.
- Web is the primary entry point. Tkinter remains as a temporary fallback and
  the CLI remains permanently supported.
- Production uses one FastAPI process to serve both `/api/v1` and the built
  React application.
- The service listens only on `127.0.0.1:5280`.
- All current CLI functions are available through Web pages.
- AI and Joplin credentials can only be changed in local environment files or
  environment variables. The browser never receives those credentials.
- `study-assistant` integration is read-only.
- Web may edit only the evidence file declared for the current checkpoint. It
  is not a general-purpose local file editor.
- Confirmed history is append-only. Corrections and checkpoint revocations are
  represented by new audit events.

## 3. Non-Goals

- No cloud account, remote synchronization, database, LAN access, or mobile
  device access.
- No write access to `study-assistant` theory state.
- No general file browser, source-code editor, terminal, or arbitrary command
  execution API.
- No browser-based editing or display of API keys or Joplin tokens.
- No WebSocket in the first release.
- No executable packaging in the first release.
- No deletion or in-place mutation of historical records.

## 4. Architecture

The selected architecture is a shared Python application-service layer:

```text
React frontend
    -> HTTP/JSON /api/v1
FastAPI web_api
    -> application use cases
Existing domain modules and integrations
    -> local JSON, study-assistant, AI, Joplin, workspace

CLI ---------> the same application use cases
Tkinter -----> the same application use cases
```

### 4.1 Application layer

Add `study_trace/application/`, organized by use case rather than transport:

- `daily.py`: current card, readiness, external-theory resolution, and task
  opening actions.
- `timer.py`: timer commands and versioned timer state.
- `closeout.py`: Green assessment, draft preparation, confirmation, and Joplin
  post-confirmation append.
- `records.py`: ordinary log/checkin flows, record history, corrections, and
  revocations.
- `analysis.py`: overview, weekly, monthly, trends, summary, syllabus, reports,
  plan views, reviews, and exports.
- `maintenance.py`: validation, plan mirror checks, migration preflight, and
  migration execution.
- `integrations.py`: sanitized health and open-local-target operations.

Application functions accept typed Python values and return structured values.
They do not print terminal output or depend on HTTP types.

### 4.2 FastAPI layer

Add `study_trace/web_api/` for:

- application construction and static asset serving;
- versioned routes and Pydantic request/response models;
- loopback, session, Origin, CSRF, and state-version checks;
- domain-error to HTTP-error mapping;
- sanitized request logging;
- single-instance identity and startup behavior.

Routes remain thin and never access JSON storage directly.

### 4.3 React layer

Add `web/` with its own `package.json` and lock file. The frontend:

- calls only same-origin `/api/v1` endpoints;
- does not call Joplin, AI, or `study-assistant` directly;
- stores only presentation preferences in browser storage;
- treats every mutation response as authoritative and refreshes stale state;
- contains no business rule that can grant completion.

### 4.4 Existing interfaces

`study_trace.__main__` keeps parsing and terminal formatting but delegates work
to application services. Tkinter is retained under the `desktop` command and
its daily workflow must delegate to the same services before Web becomes the
default entry. Existing domain modules remain the source of truth for plan
selection, timer transitions, Green validation, storage, and analysis.

## 5. Entry Points and Lifecycle

```powershell
python -m study_trace
```

Starts or reuses the local Web service and opens `http://127.0.0.1:5280`.

```powershell
python -m study_trace web --no-open
python -m study_trace desktop
```

The first command starts Web without opening a browser. The second starts the
retained Tkinter dashboard. Existing named CLI commands and arguments keep
their behavior.

Before starting a server, the launcher probes a versioned identity endpoint.
It reuses the port only when the responder is a compatible `study_trace`
instance. Another process on port 5280 produces an actionable error; the
launcher does not silently choose another port. `STUDY_TRACE_PORT` may override
the port locally, but the host remains loopback-only.

Closing the browser does not stop the service or timer. `Ctrl+C` or the Windows
stop script stops the service without clearing or stopping an active timer.

## 6. Information Architecture

The application uses a dense desktop work surface with fixed left navigation
and a fixed timer bar.

### 6.1 Today

- current and only executable checkpoint;
- readiness and stop-at guidance;
- theory, workspace, and Joplin entry actions;
- timer controls and recovered timer state;
- allowlisted Green evidence editor and deterministic verification;
- AI or local closeout draft;
- explicit final confirmation.

The main area uses two columns: execution content on the left and evidence /
closeout tabs on the right. Narrow windows collapse navigation and stack these
regions without overlap.

### 6.2 Records

- ordinary `log` form;
- guided `checkin` flow;
- append-only record history, filtering, and audit events;
- CSV export.

Ordinary records cannot select a phase-two checkpoint, cannot receive
`confirmed_closeout_v1`, and never advance phase-two progress.

### 6.3 Analysis

- overview;
- weekly, monthly, and trends;
- summary generation;
- report generation, local history, and download.

### 6.4 Plan and reviews

- syllabus;
- plan progress;
- plan mirror check;
- plan Markdown export;
- 1/7/30 review queue.

### 6.5 Tools

- data validation;
- migration preflight and execution;
- integration health;
- sanitized diagnostics and recent service errors.

The legacy `analyze` command is not a separate page because its capabilities
are represented by the analysis views.

### 6.6 CLI parity matrix

| CLI command | Web location |
|---|---|
| no arguments / `daily-plan` | Today |
| `timer start/pause/resume/stop/status` | Today timer bar |
| `verify` | Today evidence tab |
| `closeout prepare/save` | Today closeout tab |
| `review list` | Plan and reviews |
| `log` | Records ordinary log |
| `checkin` | Records guided checkin |
| `overview` | Analysis overview |
| `weekly` / `monthly` / `trends` | Analysis time views |
| `summary` | Analysis summary |
| `syllabus` | Plan and reviews |
| `report` | Analysis reports |
| `plan` | Plan and reviews |
| `plan-check` | Plan and reviews integrity check |
| `plan-export` | Plan and reviews export |
| `export` | Records CSV export |
| `validate` | Tools data validation |
| `migrate-legacy` | Tools migration |
| `analyze <command>` | Covered by the corresponding Analysis view |

## 7. API Surface

The internal API is versioned and grouped as follows:

```text
/api/v1/session
/api/v1/identity
/api/v1/daily-plan
/api/v1/timer/*
/api/v1/evidence/*
/api/v1/closeout/*
/api/v1/records/*
/api/v1/analysis/*
/api/v1/plan/*
/api/v1/reviews/*
/api/v1/maintenance/*
/api/v1/integrations/health
/api/v1/local-actions/*
```

FastAPI OpenAPI documentation is enabled only when
`STUDY_TRACE_ENV=development` and is disabled in the default production mode.
The HTTP API is not a supported automation surface in the first release.
PowerShell and other automation continue to use the CLI. No long-lived external
write token is issued.

### 7.1 Error contract

Errors return a stable code, Chinese user-facing message, actionable details,
and request ID. They never return stack traces or secrets.

- `400/422`: malformed input or unmet domain contract;
- `401/403`: invalid session, Origin, CSRF, or local-action authorization;
- `404`: missing resource;
- `409`: stale execution card, timer, draft, or file version;
- `503`: external integration unavailable;
- `500`: sanitized internal error, with full details only in the local log.

## 8. Daily Closure Flow

1. Web reads the current plan and its state version.
2. Timer start derives task and checkpoint from the current server-side card;
   the browser cannot choose a later checkpoint.
3. The learner performs the current practice action.
4. Web may edit only the declared current-checkpoint evidence file.
5. Deterministic verification returns missing fields, hard facts, and errors.
6. Timer stop freezes and archives the matching session.
7. The learner explicitly requests an AI or local closeout draft.
8. Web displays the draft, theory questions, evidence, support level, outcome,
   blocker, and next checkpoint for review.
9. Final confirmation causes the backend to reload the current card, timer,
   Green evidence, and state versions.
10. The backend appends a confirmed record under the write lock only when every
    closure condition is satisfied.
11. Joplin append runs after the main record is durable. Its failure is reported
    but does not roll back the main record.
12. Web refreshes and displays only the adjacent next checkpoint.

The browser cannot submit authoritative duration, authority, arbitrary evidence
paths, or a different checkpoint. Theory and practice remain independent.

## 9. Timer

The existing state machine remains authoritative:

```text
idle -> running -> paused -> running -> stopped/idle
```

- Only one active session exists globally.
- Start binds the current task and checkpoint and creates a `session_id`.
- Pause time is excluded from elapsed focus time.
- Browser refresh or closure does not change timer state.
- Stop archives the session; confirmation requires the matching stopped
  session.
- `stop_at` produces a reminder and never force-stops the timer.
- `study-assistant` theory time remains a non-additive detail.
- At most 200 stopped sessions are retained, matching current behavior.

The browser displays a local one-second tick derived from server timestamps and
reconciles with the API every five seconds, on window focus, after mutations,
and after conflicts. No WebSocket is required.

## 10. Persistence and Concurrency

No database is introduced. Existing files remain authoritative:

- `data/study_log.json` for records and audit events;
- `data/session_timer.json` for timer state and session history;
- `data/checkin-drafts/` for recoverable drafts;
- `data/plan_v7.json` for explicitly approved plan settings;
- `data/exports/` for Web-created exports;
- `logs/` for sanitized service logs.

All writes use the existing cross-process native file lock, atomic replacement,
and backups. Timer persistence must join the same lock discipline. FastAPI also
serializes mutations within its process.

State-bearing responses include an ETag computed from a canonical serialization
of the authoritative files used by that response. Mutations require the ETag
the user reviewed through `If-Match`. A stale value returns `409`; the server
never uses last-write-wins. This applies across browser tabs, CLI, Tkinter, and
Web.

Drafts survive browser refresh but have no completion authority. A draft can be
explicitly discarded because it is not a historical record. Migration is
blocked while a timer is running or paused or an undiscarded closeout draft
exists.

## 11. Append-Only Corrections and Revocations

Confirmed records are never replaced or deleted. Two event authorities are
added:

```json
{
  "type": "record_correction",
  "authority": "confirmed_correction_v1",
  "record_id": "...",
  "target_record_id": "...",
  "changes": {},
  "reason": "...",
  "created_at": "..."
}
```

```json
{
  "type": "closeout_revocation",
  "authority": "confirmed_revocation_v1",
  "record_id": "...",
  "target_record_id": "...",
  "task_id": "...",
  "checkpoint_id": "...",
  "reason": "...",
  "created_at": "..."
}
```

For an ordinary record, `changes` may contain only `date`, `content`,
`category`, `blocks`, `stuck_point`, `next_start`, `task_mode`, `support_level`,
`notes`, `estimate_minutes`, `variance_reason`, `outcome`, `outcome_summary`,
`blocker`, and `next_checkpoint`. `duration_hours` is additionally allowed only
when the target record does not use `duration_source: study_trace_timer`. For a
confirmed closeout, only `outcome_summary`, `blocker`, and `notes` may be
corrected. A correction must target a base record, not another correction or
revocation event.

Corrections cannot change authority, record IDs, task/checkpoint identity,
timer-derived duration, theory gate, checkpoint result, or original evidence.

A revocation removes only the targeted closeout event from derived completion.
The original record and evidence remain visible. Re-completion requires a new
matching timer session, theory pass, practice, Green evidence, and confirmation.
Revocation is a high-risk Tools action that previews progress impact and
requires typing the checkpoint ID. Repeated revocation of the same closeout is
rejected with `409`.

If the revoked checkpoint belongs to an already approved phase, derived plan
state becomes `reapproval_required`. The original approval remains in the audit
history, but phase advancement and phase-six activation fail closed until a new
manual phase approval is recorded after re-completion.

## 12. Security

- Bind only to loopback.
- Generate an in-memory random session secret at startup.
- Establish an `HttpOnly`, `SameSite=Strict` session cookie from the served app.
- Require strict Host and Origin checks plus a CSRF header for mutations.
- Do not return or log request bodies containing evidence, notes, or secrets.
- Keep AI and Joplin credentials in backend environment configuration only.
- Validate every evidence path against the current task declaration and
  workspace root.
- Write Web exports only under `data/exports/`; also return them as browser
  downloads. CLI output-path behavior remains unchanged.
- Restrict local application launching to validated current-task theory URLs,
  work directories, evidence files, and Joplin targets.
- Require typed `MIGRATE` confirmation after a migration preflight.

## 13. External Integrations

### 13.1 study-assistant

Use only its explicit read API, primarily `GET /api/study-trace/plans`, to obtain
theory availability, answered exercise count, theory minutes, and weak points.
Deep links open the associated theory page. `study_trace` never writes theory
completion, answers, time, or mastery.

If the service is unavailable, practice remains available but the theory gate
is unverifiable. Integration health may show the last successful connection
time, but cached theory values are not returned as current facts and cannot
satisfy closure.

### 13.2 AI

AI is called only after the learner clicks the draft action. A local-question
mode is always available. Failures automatically fall back to local questions
and are visibly labeled. The model may generate drafts, questions, and Green
candidates but cannot grant completion or write the main record.

### 13.3 Joplin

The backend alone reads `JOPLIN_TOKEN`. Web receives only configured/connected
state. Task notes may be opened or created through the backend, and confirmed
closeout text is appended after main-record persistence. Joplin failure does
not block valid practice recording.

## 14. Interaction Design

The UI is a restrained operational tool, not a landing page:

- compact headings and stable control dimensions;
- neutral surfaces, green pass state, amber review state, red danger state, and
  blue links/current navigation;
- Lucide icons with text for commands and tooltips for unfamiliar icons;
- switches and checkboxes for binary state, segmented controls for outcome,
  menus for finite option sets;
- no decorative hero, nested cards, oversized type, gradients, or ornamental
  backgrounds;
- explicit loading, empty, degraded, conflict, stale-draft, migration, export,
  and external-service states;
- no overlapping text or controls at supported desktop and narrow widths.

## 15. Windows Operation

Provide:

- `windows-setup.cmd`: verify prerequisites, install Python and npm dependencies,
  and build React;
- `windows-start.cmd`: start or reuse Web and open the browser;
- `windows-stop.cmd`: stop Web without changing timer state;
- `daily_checkin.bat`: Web launcher;
- `desktop.bat`: retained Tkinter launcher.

Do not commit `web/dist/`. A missing build produces an explicit setup/build
instruction and never silently starts a development server.

## 16. Testing

### 16.1 Python

- Preserve all existing tests.
- Add application-service unit tests.
- Add FastAPI route and schema tests.
- Test session, Origin, CSRF, path traversal, arbitrary writes, and secret
  redaction.
- Test timer transitions, duplicate mutations, process locks, ETags, and 409s.
- Test corrections, revocations, and re-completion.
- Test CLI and Web result parity.
- Replace `study-assistant`, AI, and Joplin with fakes.

### 16.2 Frontend and end-to-end

- Use Vitest and Testing Library for components and state transitions.
- Use Playwright against an isolated FastAPI instance for the complete daily
  loop, ordinary records, analysis, report/export, validation, migration
  preflight, external degradation, and multi-tab conflicts.
- Capture desktop and narrow-window screenshots and verify nonblank rendering,
  overflow, overlap, and control reachability.
- All tests isolate `STUDY_TRACE_DATA_DIR` and must not open the real GUI, touch
  real data, or call live integrations.

Required final verification:

```powershell
python -m pytest -q
python -m compileall -q study_trace run.py
python tests\check_integration_raw.py
python tools\smoke_learning_loop.py
npm run lint --prefix web
npm run test --prefix web
npm run build --prefix web
npm run test:e2e --prefix web
```

## 17. Delivery Sequence

1. Extract application services while keeping CLI behavior green.
2. Add FastAPI, security middleware, error contracts, and isolated tests.
3. Deliver the complete Today/timer/evidence/closeout workflow.
4. Cover Records, Analysis, Plan and Reviews, and Tools.
5. Add corrections, revocations, migration safeguards, and cross-interface
   concurrency.
6. Complete responsive interaction states, Windows scripts, and end-to-end
   tests.
7. Run the full acceptance suite before switching the default entry from
   Tkinter to Web.

## 18. Acceptance Criteria

The design is implemented only when all of the following are proven:

1. `python -m study_trace` opens the local Web app on port 5280 and reuses only
   a compatible existing instance.
2. Every current CLI capability has a corresponding Web workflow, while the
   original CLI commands remain functional.
3. Web and CLI produce equivalent domain results through shared application
   services; Web never shells out to the CLI.
4. The daily page exposes only the first unclosed checkpoint.
5. Theory and practice states remain independent.
6. Timer state survives browser closure, excludes pauses, and is required for
   confirmed closeout.
7. Green rejects source-only, timestamp-only, missing, empty, malformed, and
   non-allowlisted evidence.
8. Main records, Joplin appends, migrations, corrections, revocations, and phase
   effects preserve their explicit confirmation boundaries.
9. AI, Joplin, and `study-assistant` degradation follows the specified rules
   without guessing progress.
10. Multiple tabs and CLI/Web concurrency return conflicts instead of silently
    overwriting data.
11. The browser cannot read secrets or perform arbitrary local file access.
12. Required Python, frontend, build, integration, and Playwright checks pass
    against isolated data.
