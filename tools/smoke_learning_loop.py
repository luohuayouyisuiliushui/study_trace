"""Run the isolated phase-two task-capability pilot end to end."""

from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import ModuleType


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from study_trace import catalog as catalog_domain
from study_trace import closeout, review, session_timer, storage, syllabus
from study_trace.daily_plan import build_daily_plan
from study_trace.workspace import PracticeWorkspace


CANONICAL_NAME = "phase2_catalog.json"
RUNTIME_NAME = "phase2_tasks.json"


def _plan_dir() -> Path:
    return Path(
        os.environ.get(catalog_domain.PLAN_DIR_ENV, catalog_domain.DEFAULT_PLAN_DIR)
    ).resolve()


def _load_catalog_compiler(plan_dir: Path) -> ModuleType:
    compiler_path = plan_dir / "tools" / "validate_phase2_catalog.py"
    spec = importlib.util.spec_from_file_location(
        "study_trace_smoke_catalog_compiler",
        compiler_path,
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载目录编译器: {compiler_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _build_isolated_catalogs(base: Path) -> tuple[dict, dict, Path, Path]:
    plan_dir = _plan_dir()
    source = plan_dir / CANONICAL_NAME
    canonical_bytes = source.read_bytes()
    canonical = json.loads(canonical_bytes.decode("utf-8"))

    catalog_dir = base / "catalog"
    catalog_dir.mkdir(parents=True, exist_ok=True)
    canonical_path = catalog_dir / CANONICAL_NAME
    runtime_path = catalog_dir / RUNTIME_NAME
    canonical_path.write_bytes(canonical_bytes)

    compiler = _load_catalog_compiler(plan_dir)
    runtime = compiler.compile_catalog(
        canonical,
        canonical_bytes=canonical_bytes,
        canonical_file=canonical_path.name,
    )
    runtime_path.write_text(
        json.dumps(runtime, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return canonical, catalog_domain.load_catalog(runtime_path), canonical_path, runtime_path


def _assistant_payload(catalog: dict) -> dict:
    topics: list[dict] = []
    seen: set[str] = set()
    for task in catalog["tasks"]:
        for reference in task.get("theory", []):
            topic_id = str(reference.get("topic_id") or "")
            if not topic_id or topic_id in seen:
                continue
            seen.add(topic_id)
            topics.append(
                {
                    "id": topic_id,
                    "title": str(reference.get("title") or topic_id),
                    "detailAvailable": True,
                    "studied": True,
                    "timeSpentSeconds": 60,
                    "answeredExercises": 1,
                    "correctExercises": 1,
                    "incorrectExercises": 0,
                    "weakPoints": [],
                    "timeLog": [],
                    "mastery": None,
                }
            )
    return {
        "contractVersion": syllabus.STUDY_TRACE_THEORY_CONTRACT_VERSION,
        "plan": {
            "id": catalog["assistant_plan_id"],
            "name": "隔离试点理论",
            "topics": topics,
        },
    }


def _run_git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def _create_practice_repository(work_root: Path, task: dict) -> Path:
    repo = PracticeWorkspace(work_root).ensure_task_dir(task)
    evidence = repo / "evidence" / "phase2-t0-01.txt"
    evidence.parent.mkdir(parents=True, exist_ok=True)
    (repo / "create-and-join.c").write_text(
        """#include <pthread.h>
#include <stdio.h>

static void *worker(void *unused) {
    (void)unused;
    puts("worker");
    return NULL;
}

int main(void) {
    pthread_t thread;
    if (pthread_create(&thread, NULL, worker, NULL) != 0) return 1;
    if (pthread_join(thread, NULL) != 0) return 2;
    return 0;
}
""",
        encoding="utf-8",
        newline="\n",
    )
    (repo / "verify.sh").write_text(
        """#!/usr/bin/env bash
set -eu
test -s create-and-join.c
for run in 1 2 3; do
  printf 'isolated capability run %s passed\n' "$run"
done
""",
        encoding="utf-8",
        newline="\n",
    )
    evidence.write_text(
        """prediction: join waits for the worker
observation: the isolated verifier passed three runs
conclusion: join controls waiting and reclamation, not print order
""",
        encoding="utf-8",
        newline="\n",
    )

    _run_git(repo, "init")
    _run_git(repo, "config", "user.email", "tests@example.com")
    _run_git(repo, "config", "user.name", "Study Trace Smoke")
    _run_git(repo, "add", "create-and-join.c", "verify.sh")
    _run_git(repo, "commit", "-m", "isolated capability artifact")
    return repo


def run_smoke(root: Path | str, *, today: str | None = None) -> dict:
    """Execute the pilot inside ``root`` and return machine-readable facts."""
    base = Path(root).resolve()
    base.mkdir(parents=True, exist_ok=True)
    data_dir = base / "data"
    work_root = base / "work"
    target_date = today or dt.date.today().isoformat()
    original_data_dir = storage.get_data_dir()

    try:
        storage.set_data_dir(data_dir)
        canonical, catalog, canonical_path, runtime_path = _build_isolated_catalogs(base)
        theory_payload = _assistant_payload(catalog)
        initial_plan = build_daily_plan(
            date=target_date,
            catalog_path=runtime_path,
            records=[],
            assistant_plan=theory_payload,
            work_root=work_root,
        )
        card = initial_plan["cards"][0]
        task = card["task"]
        _create_practice_repository(work_root, task)

        started_at = dt.datetime.fromisoformat(f"{target_date}T10:00:00+00:00")
        session_timer.start(
            task["id"],
            action_id=card["action_id"],
            execution_model=card["execution_model"],
            focus_step_id=str((card.get("focus_step") or {}).get("id") or ""),
            now=started_at,
        )
        session = session_timer.stop(now=started_at + dt.timedelta(minutes=5))

        prepared = closeout.prepare_closeout(
            card,
            use_ai=False,
            work_root=work_root,
        )
        draft = prepared["draft"]
        draft.update(
            {
                "outcome_summary": "隔离完成 T0-01 能力复验",
                "support_level": "独立",
                "theory_gate_passed": True,
                "theory_notes": "闭卷解释 create、run、join、reclaim 时间线。",
                "prediction": "join 会等待工作线程结束。",
                "observation": "隔离 verifier 连续三次通过。",
                "conclusion": "join 保证等待和回收，不保证打印先后顺序。",
                "generative_help_used": False,
            }
        )
        receipt = closeout.confirm_closeout(
            draft,
            card,
            confirmed=True,
            record_date=target_date,
            work_root=work_root,
            sync_joplin=False,
            draft_path=prepared["draft_path"],
        )
        records = storage.load_all()
        refreshed = build_daily_plan(
            date=target_date,
            catalog_path=runtime_path,
            records=records,
            assistant_plan=theory_payload,
            work_root=work_root,
        )
        next_card = refreshed["cards"][0]
        next_day = (dt.date.fromisoformat(target_date) + dt.timedelta(days=1)).isoformat()
        reviews = review.project_review_queue(
            records,
            catalog["review_policy"],
            next_day,
        )

        canonical_hash = hashlib.sha256(canonical_path.read_bytes()).hexdigest()
        projection_hash = catalog["projection_metadata"]["canonical_sha256"]
        return {
            "state": "pass",
            "isolated_root": str(base),
            "canonical_path": str(canonical_path),
            "runtime_path": str(runtime_path),
            "workspace_root": str(work_root),
            "canonical_schema_version": canonical["schema_version"],
            "runtime_schema_version": catalog["schema_version"],
            "projection_hash_matches": canonical_hash == projection_hash,
            "initial_action_id": card["action_id"],
            "session": session,
            "record": receipt["record"],
            "record_count": len(records),
            "next_task_id": next_card["task_id"],
            "next_execution_model": next_card["execution_model"],
            "review_dimensions": [item["dimension"] for item in reviews],
        }
    finally:
        storage.set_data_dir(original_data_dir)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="study-trace-smoke-") as temp_dir:
        result = run_smoke(temp_dir)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
