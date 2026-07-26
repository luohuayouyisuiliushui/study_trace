# Audit Record

## Scope And Baseline

- Audit date: 2026-07-24.
- Workspace: `C:\.a\study_trace`, readable and writable.
- Reasonix: unavailable. `Get-Command reasonix_batch` and `Get-Command reasonix` returned no command; all audit operations used PowerShell, `rg`, and Python.
- Git: a repository exists but `master` has no commits. The complete worktree is therefore treated as a protected user baseline. No pre-existing product change was reverted.
- Initial protected `TODO.md`: SHA-256 `20A20CBFF3C20EC6E1CB1E9C3398ED3AD6D8D0BB6910B4D722260ECF1981A411`; content stated that no items were pending.
- Allowed modification scope after planning: project source, tests, launch scripts, and project documentation under this root. Prohibited directories: `.git/`, `__pycache__/`, `data/`, `logs/`, `.reasonix/`, dependency and build directories. Prohibited commands: `git reset --hard`, `git clean -fd`, broad recursive deletion, and any command that rewrites unknown user files.

## Frozen Source Inventory

The source tree was enumerated once before module assessment. It contains 11 package modules, `run.py`, two batch launchers, 11 pytest files, and one standalone integration script. There is no `pyproject.toml`, `requirements*.txt`, `setup.py`, `package.json`, CI workflow, or dependency lock file.

## Expected Behaviour Sources

1. Current user requests, including report-only inferred tags for missing category/material/action fields.
2. `AGENTS.md`, especially read-only analysis, no duplicate time accounting, explicit confirmation for dialogue writes, and test-data isolation.
3. Passing pytest assertions.
4. Python/Tkinter and filesystem semantics.

The current report-tag behaviour is intentionally report-only: it is marked as inferred and does not alter `study_log.json`, so it does not conflict with the dialogue rule that optional facts remain unrecorded unless the user explicitly supplies them.

## Test Baseline

| Command | Exit | Result | Classification |
|---|---:|---|---|
| `python -m pytest -q` | 0 | 270 passed | Baseline pass |
| `python -m compileall -q study_trace run.py` | 0 | No output | Baseline pass |
| `python tests/check_integration_raw.py` | 0 | 37/37 checks passed | Baseline pass |
| `python -m study_trace validate` | 0 | 23 data-quality notices | Existing user data; not a test failure |

`validate` reported missing `record_id` values on legacy records and two historical empty study records. These are existing data-quality notices; the audit does not rewrite user learning data.

The standalone script created an opaque `tempfile.mkdtemp()` directory and removed it internally. Its path was not emitted, so cleanup cannot be reconciled against a per-run ledger. This is tracked as `L-2` rather than claimed as fully auditable cleanup.

## Dependency Audit

Runtime code uses the Python standard library. Tests use installed `pytest 9.1.1` and `freezegun 1.5.5`, but there is no declared dependency manifest. Package vulnerability audit is therefore not applicable and cannot be made reproducible until a dependency manifest exists.

## Test Matrix

| Target | Normal | Boundary | Exception | Regression | Integration | Status |
|---|---|---|---|---|---|---|
| Record append | Add one record | Two concurrent appends | Lock timeout | No record loss | Summary/daily log refresh | `[缺失待补]` H-1 concurrency regression |
| GUI provenance | Untouched assistant prefill | Manual edit after prefill | Empty duration | Do not label edited value as assistant | Saved record does not repeat aggregate exercise totals | `[缺失待补]` M-1 |
| STATUS cache | Parse then update | Multiple dates | Missing file | Read after write is fresh | GUI/status flow | `[缺失待补]` M-2 |
| v7 plan | Valid read and update | Week 1 / non-contiguous phase IDs | Invalid status/week, missing file | Status/report read does not create plan | Isolated analysis does not read production plan | `[缺失待补]` M-3 |
| Analysis resilience | Valid records | Same-day ordering | Malformed individual record | Summary/report stay available | CLI summary | `[缺失待补]` M-4 |
| Launcher/docs | Local script path | Directory with spaces | Python unavailable | Current block schedule and inferred-tag wording | `analyze.bat status` | `[缺失待补]` L-1 |
| Raw integration cleanup | Temporary root created | Normal and failing exit | Cleanup failure | No untracked temporary root | Standalone script | `[缺失待补]` L-2 |

## Failure Classification

No executable baseline failures occurred. Static review identified the product risks and documentation/test-infrastructure deficits listed in `TODO.md`; they were not misclassified as passing merely because the current suite is green.
