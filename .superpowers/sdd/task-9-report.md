# Task 9 Report: Records, Analysis, Plan, Reviews, and Tools

Status: DONE_WITH_CONCERNS

## Delivered

- Added Records, Analysis, Plan/Reviews, and Tools workflows to the React app.
- Added append-only history, correction, typed checkpoint revocation, ordinary
  log/checkin confirmation, CSV/report/plan export downloads, and report export
  history refresh.
- Added analysis views, plan mirror checks, review confirmation, validation,
  migration preflight and exact `MIGRATE` confirmation.
- Added local-only export listing/downloads. Export creator responses expose only
  a basename download token, never server paths.
- Added sanitized integration diagnostics containing only request ID, stable
  error code, and status. Added backend-only Joplin failure sanitization,
  including legacy draft projection, so URL/token exception strings cannot reach
  the Web response.

## RED to GREEN Evidence

- RED: `npm run test -- --run src/features/analysis/AnalysisPage.test.jsx`
  failed because `older_report.md` was not fetched/rendered from `/api/v1/exports`.
  GREEN: the focused frontend suite passed after loading export history and
  refreshing it after report generation.
- RED: focused Python tests failed for export `path` fields, missing diagnostics,
  and a Joplin `?token=SECRET` error reflected in the closeout response.
  GREEN: `20 passed` after basename-only exports, bounded diagnostic metadata,
  and fixed Joplin messages.
- RED: legacy draft projection retained a Joplin URL/token string.
  GREEN: `python -m pytest -q tests/test_web_closeout.py` returned `4 passed`.

## Verification

- `python -m pytest -q tests/test_web_exports.py tests/test_web_maintenance.py tests/test_web_closeout.py tests/test_closeout.py` - 20 passed
- `npm run test -- --run src/features/analysis/AnalysisPage.test.jsx src/features/tools/ToolsPage.test.jsx` - 2 files, 2 tests passed
- `python -m pytest -q` - 487 passed
- `python -m compileall -q study_trace run.py` - passed
- `python tests\\check_integration_raw.py` - 37 passed, isolated temporary root cleaned up
- `python tools\\smoke_learning_loop.py` - pass, isolated temporary root
- `npm run lint` - passed
- `npm run test` - 10 files, 35 tests passed
- `npm run build` - passed
- `npm audit` - 0 vulnerabilities
- `git diff --check` - passed

## Self-review

- Ordinary record payloads never submit phase-two task/checkpoint, timer,
  authority, or theory-gate fields.
- The backend remains authoritative for first-checkpoint selection, theory and
  practice separation, timer and Green evidence closure gates.
- Mutations retain explicit confirmation: ordinary log/checkin, reviews,
  revocations, and migration use their specified confirmation controls.
- Browser exports are restricted to `data/exports` and approved CSV/Markdown
  basenames; no arbitrary server path or credential editor is exposed.
- Diagnostics omit paths, request bodies, credentials, and raw exception text.

## Concerns / Handoff

- Design section 6.1 calls for Today entry actions for theory, workspace, and
  Joplin. They are not delivered by these Task 9 pages and should be completed
  before Task 10 acceptance rather than silently treated as covered.
- No Playwright `test:e2e` script exists in `web/package.json`, so the specified
  end-to-end browser verification cannot be run in this repository state.

## Task Review Findings To Fix

- Implement a real guided check-in flow with conditional questions and draft review.
- Move closeout revocation into Tools and preview checkpoint/phase impact before submit.
- Use typed controls and complete allowlisted fields for corrections.
- Reset evidence and explicit confirmation for every review queue item.
- Route CSV export through shared busy/error handling.
- Enforce ordinary-record and correction confirmation in the backend request contract.

## Follow-up Fix Evidence

- Added a real guided check-in preview/save flow with conditional questions,
  draft review, and a separate save confirmation.
- Moved revocation to Tools with a read-only checkpoint/phase impact preview;
  the final request still requires the typed checkpoint ID.
- Added typed correction controls, the complete ordinary-record allowlist, and
  a separate `确认追加更正` checkbox whose state resets when the correction
  changes or closes.
- Reset review evidence and confirmation whenever the queue head changes and
  routed CSV export through the shared busy/error state.
- Enforced `confirmed: true` in the backend contracts for ordinary records,
  guided check-ins, and corrections.

Fresh verification after the follow-up fixes:

- `npm run test -- --run src/features/records/RecordsPage.test.jsx` - 4 passed
- `npm run lint` - passed
- `npm run test` - 10 files, 37 tests passed
- `npm run build` - passed
- `npm audit` - 0 vulnerabilities
- `python -m pytest -q tests/test_web_exports.py tests/test_web_security.py tests/test_web_cli_parity.py tests/test_web_maintenance.py tests/test_web_closeout.py` - 40 passed

## Review Follow-up Evidence

- Optional blank guided numeric answers now require the explicit `跳过` action;
  the focused regression test passes.
- Guided-checkin and revocation mutation handlers now apply the returned ETag
  before refreshing stale resource state.
- Removed the unused records route save-action parameter.

Fresh full verification after these changes:

- `npm run lint` - passed
- `npm run test` - 11 files, 38 tests passed
- `npm run build` - passed
- `npm audit` - 0 vulnerabilities
- `python -m pytest -q` - 490 passed
- `python -m compileall -q study_trace run.py` - passed
- `python tests\\check_integration_raw.py` - 37 passed, isolated temporary root cleaned up
- `python tools\\smoke_learning_loop.py` - pass, isolated temporary root
