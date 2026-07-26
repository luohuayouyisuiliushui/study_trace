# Modules

This assessment is frozen for the implementation phase. Evidence comes from the source inventory and baseline in `AUDIT_RECORD.md`; no module was re-tested during this assessment.

## Missing Baseline

- No reproducible dependency manifest or lock file; dependency audit is unavailable.
- No CI configuration or package-level test command declaration.
- No committed Git baseline; all pre-existing files are user-protected working-tree content.
- GUI workflows lack display-capable automated coverage and remain partly manual.

## 1. Entrypoints And CLI `[已评估]`

- Paths: `run.py`, `study_trace/__main__.py`, `daily_checkin.bat`, `analyze.bat`.
- Responsibility and entry: GUI launch, direct analysis commands, CSV/report export, CLI logging, and terminal check-in.
- Dependencies: `gui`, `storage`, `analyze`, `dialogue`; standard-library `argparse` and filesystem APIs.
- Tests: `tests/test_v2_changes.py`, `tests/test_dialogue.py`, CLI cases in `tests/test_analyze.py`.
- Structure: command dispatch is centralised in `__main__.py`; `run.py` is a GUI compatibility entrypoint.
- Logic and protocol: CLI parsing and confirmation boundaries are explicit. `analyze.bat` contradicts its portable sibling by hard-coding an obsolete project path.
- Test evidence: CLI and export behaviours passed in the 270-test baseline; batch execution is not automated.
- Side effects: `log` writes primary data and marker; `report` writes a derived report; GUI writes records and may sync external `STATUS.md`.
- Maintainability: the entrypoints have duplicated GUI exception handling, but that is low risk.
- Risks and actions: `[中]` stale batch location and missing Python fallback are `L-1`; otherwise no change planned.

## 2. Persistence And Derived Daily Log `[已评估]`

- Paths: `study_trace/storage.py`.
- Responsibility and entry: schema validation, atomic primary-data writes, backup/recovery, marker handling, summary and daily-log refresh.
- Dependencies: standard-library JSON/filesystem APIs; calls `analyze`, `profile`, and optional `status_md`.
- Tests: `tests/test_storage.py`, `tests/test_v2_changes.py`, integration tests.
- Structure: validation and atomic writes are concentrated here; derived outputs are refreshed after successful primary save.
- Logic and protocol: validation is broad and backup recovery is conservative. `add_record()` reads records before `save_all()` takes the write lock, so two writers can each merge against the same stale snapshot and the later save can discard the earlier record.
- Test evidence: recovery, validation, daily-log rendering, and isolated-path tests passed. There is no concurrent append regression test.
- Side effects: writes `study_log.json`, backup, summary, daily log, marker, and optional external `STATUS.md`.
- Maintainability: write-lock ownership is split between functions, obscuring the required read-modify-write transaction.
- Risks and actions: `[高]` data-loss race is `H-1`; `[低]` summary-error logging does not ensure the error-log parent exists, retained as residual risk because no baseline failure reproduced it.

## 3. Analysis And Reporting `[已评估]`

- Paths: `study_trace/analyze.py`.
- Responsibility and entry: status, weekly/monthly/trend aggregation, summary refresh, Markdown report, and CSV export.
- Dependencies: `storage`, `tagging`, `syllabus`, `status_md`, `plan_progress`, `profile`.
- Tests: `tests/test_analyze.py`, `tests/test_analyze_extra.py`, `tests/test_integration.py`, `tests/test_tagging.py`.
- Structure: public analytics functions are reasonably separated; report composition remains a long single function.
- Logic and protocol: report tags are explicitly resolved in a report-only copy. Several public paths assume every record is a dictionary with a string date and numeric fields; a syntactically valid but manually malformed record can raise during range filtering, aggregation, or report generation. Same-day report latest selection ignores `created_at`.
- Test evidence: 270-test baseline passed; malformed-record report and same-day ordering cases are absent.
- Side effects: `build_summary()` writes only the derived summary; report writes only through the CLI wrapper.
- Maintainability: report rendering combines external integration, analysis, and Markdown layout, but current scope only hardens its input boundary.
- Risks and actions: `[中]` resilient read-only handling and deterministic latest selection are `M-4`; `[低]` report function size is not scheduled for refactor.

## 4. Dialogue Check-in `[已评估]`

- Paths: `study_trace/dialogue.py`.
- Responsibility and entry: fact-only question schema, type-specific validation, draft review, explicit confirmation, and local save.
- Dependencies: `storage`, standard-library date and numeric checks.
- Tests: `tests/test_dialogue.py`.
- Structure: a cohesive in-memory session object protects the confirmation boundary.
- Logic and protocol: mandatory facts and assistant-time relation are enforced for today; backfills do not touch external `STATUS.md`.
- Test evidence: normal, validation, cancellation, time relation, and CLI schema tests passed.
- Side effects: only confirmed save writes the primary record and marker.
- Maintainability: questions are declared data and validation is local.
- Risks and actions: no confirmed product defect; report-only inferred tags do not affect this module.

## 5. Tkinter GUI `[已评估]`

- Paths: `study_trace/gui.py`.
- Responsibility and entry: questionnaire UI, single-instance lock, assistant prefill, STATUS prefill, and record collection.
- Dependencies: Tkinter, `storage`, `syllabus`, optional `status_md`.
- Tests: helper coverage in `tests/test_v2_changes.py`; no headless widget-flow test.
- Structure: one large `StudyForm` owns both UI layout and persistence preparation.
- Logic and protocol: it displays aggregate study-assistant exercise statistics, then persists those cumulative values on each daily record. Analytics subsequently sum these snapshots as if they were daily observations. It also keeps `duration_source="study-assistant"` after the user edits an auto-filled duration.
- Test evidence: block-hour helper tests passed; no coverage verifies the collected GUI record or manual edit of auto-filled duration.
- Side effects: writes primary data, marker, and optional external `STATUS.md`.
- Maintainability: UI construction is large, but the scheduled change is confined to collected data and source provenance.
- Risks and actions: `[中]` duplicated exercise totals and stale duration provenance are `M-1`; `[低]` GUI full-flow verification remains `[仅手动]` because the baseline environment is headless.

## 6. study-assistant Integration `[已评估]`

- Paths: `study_trace/syllabus.py`.
- Responsibility and entry: discover/read external plans, match topics, aggregate time/exercise statistics, and explicit external plan mutations.
- Dependencies: external JSON plan directory and standard-library filesystem APIs.
- Tests: `tests/test_syllabus.py`.
- Structure: read and write operations are in the same module but exposed as separate functions.
- Logic and protocol: read APIs are used for daily analysis; writes require explicit caller action. Topic matching remains intentionally fuzzy and is not used to auto-complete a topic.
- Test evidence: parsing, matching, write helpers, time and exercise aggregation passed.
- Side effects: the three mutation APIs write external project data; no scheduled code change touches them.
- Maintainability: process cache can be stale after external edits, but no current user-facing failure was demonstrated.
- Risks and actions: `[low]` plan-id path validation and cross-process cache refresh are residual risks, not scheduled in this incremental pass.

## 7. External STATUS.md `[已评估]`

- Paths: `study_trace/status_md.py`.
- Responsibility and entry: locate, parse, merge-update, and compare external daily-plan entries.
- Dependencies: external `STATUS.md`, `storage` only for diagnostic logging and explicit Must status lookup.
- Tests: `tests/test_status_md.py`.
- Structure: parsing and formatting are separated from update helpers.
- Logic and protocol: a 30-second cache is not invalidated after `upsert_status_entry()` writes. A same-process read immediately after a write can return stale fields.
- Test evidence: parsing, updates, and Must-status semantics passed; parse-then-write-then-read freshness is absent.
- Side effects: updates only the resolved external status path.
- Maintainability: cache invalidation is a narrow fix.
- Risks and actions: `[中]` stale post-write reads are `M-2`.

## 8. v7 Plan Progress `[已评估]`

- Paths: `study_trace/plan_progress.py`.
- Responsibility and entry: load/save structured v7 plan, checklist/phase/week mutation, and report/export rendering.
- Dependencies: `data/plan_v7.json` and standard-library JSON/filesystem APIs.
- Tests: `tests/test_plan_progress.py`; indirectly read by analysis tests.
- Structure: read and mutating APIs share `load_plan()`. The status/report read path calls it without distinguishing missing-data behaviour.
- Logic and protocol: a read-only status/report invocation creates a default plan when the file is missing, violating the repository's read-only-analysis rule. Phase status and week values are not validated. The autouse test fixture does not redirect this module, so broad analysis tests can read the real v7 plan.
- Test evidence: save/load, checklist, phase progression, and week progression passed. Missing-plan read-only, invalid values, and global fixture isolation are absent.
- Side effects: mutations rewrite `plan_v7.json` and its backup.
- Maintainability: narrow read/mutate API split and validation will remove implicit side effects.
- Risks and actions: `[中]` read-only and test-isolation boundary plus input validation are `M-3`.

## 9. Profile State `[已评估]`

- Paths: `study_trace/profile.py`.
- Responsibility and entry: profile-state persistence, completeness calculation, question-gap prioritisation, and text formatting.
- Dependencies: `storage` data paths via environment conventions; standard-library JSON/filesystem APIs.
- Tests: `tests/test_profile.py`.
- Structure: state file injection makes unit tests practical.
- Logic and protocol: profile answers are deliberately separate from learning records and no automatic enrichment occurs.
- Test evidence: state persistence, gap limits, completeness, and formatting passed.
- Side effects: `record_answer` and `mark_asked` write profile state.
- Maintainability: unused `_record_history()` targets a base path rather than the runtime data directory, but it is not called.
- Risks and actions: no active change; unused history helper is a `[low]` residual risk.

## 10. Report Tagging `[已评估]`

- Paths: `study_trace/tagging.py`.
- Responsibility and entry: deterministic category/material/action inference only for report rendering.
- Dependencies: `storage` tag option constants.
- Tests: `tests/test_tagging.py`.
- Structure: pure resolver plus non-mutating report overlay.
- Logic and protocol: explicit tag values win; missing values are visibly marked as inferred and original records are not changed.
- Test evidence: inference, user-value precedence, report display, and no mutation passed.
- Side effects: none.
- Maintainability: keyword rules are transparent but necessarily conservative.
- Risks and actions: no change required in this pass.

## 11. Test Harness And Scripts `[已评估]`

- Paths: `tests/`, `tests/check_integration_raw.py`, `tests/conftest.py`.
- Responsibility and entry: pytest unit/integration coverage and one standalone end-to-end script.
- Dependencies: `pytest`, `freezegun`, temporary filesystem fixtures.
- Tests: self-hosting suite; baseline 270 pytest assertions and 37 standalone checks passed.
- Structure: `conftest.py` redirects storage and summary paths globally, while individual fixtures redirect other modules.
- Logic and protocol: the standalone script uses an anonymous temporary directory and broad `shutil.rmtree()` without a test-run ledger. Plan-progress isolation is not globally applied.
- Test evidence: passing baseline does not prove cleanup path accounting or that every analysis path avoids the real plan file.
- Side effects: temporary files only when fixtures are respected; standalone script cleans its own opaque temporary root.
- Maintainability: cleanup and isolation can be strengthened without changing product behaviours.
- Risks and actions: `[low]` auditable standalone cleanup is `L-2`; plan fixture isolation is included in `M-3`.

## 12. Documentation And Legacy Launcher `[已评估]`

- Paths: `README.md`, `USAGE.md`, `AGENTS.md`, `analyze.bat`, `daily_checkin.bat`.
- Responsibility and entry: operating rules, user documentation, and Windows launch shortcuts.
- Dependencies: command names and storage block constants.
- Tests: no documentation parser or batch-script test.
- Structure: `AGENTS.md` is the authoritative runtime guide; `USAGE.md` is a user guide with known historical drift.
- Logic and protocol: `analyze.bat` hard-codes `C:\.a\study_trace`; `USAGE.md` shows obsolete block times. Public docs do not describe report-only inferred tags added for the current user request.
- Test evidence: static comparison against current code; no executable batch coverage.
- Side effects: launch scripts can start commands; docs have none.
- Maintainability: paths and time labels should have one source of truth, but the current focused change only corrects known drift.
- Risks and actions: `[low]` launcher/documentation corrections are `L-1`.
