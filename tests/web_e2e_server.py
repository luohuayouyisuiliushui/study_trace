"""Run a fully isolated study_trace server for Playwright."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RESULTS_ROOT = (ROOT / "web" / "test-results").resolve()
RUNTIME = (RESULTS_ROOT / "e2e-runtime").resolve()
if RUNTIME.parent != RESULTS_ROOT:
    raise RuntimeError("E2E runtime escaped web/test-results")
if RUNTIME.exists():
    shutil.rmtree(RUNTIME)

DATA = RUNTIME / "data"
PLAN = RUNTIME / "plan"
WORK = RUNTIME / "work"
for path in (DATA, PLAN, WORK):
    path.mkdir(parents=True, exist_ok=True)

os.environ.update(
    {
        "STUDY_TRACE_DATA_DIR": str(DATA),
        "STUDY_PLAN_V7_DIR": str(PLAN),
        "STUDY_WORK_ROOT": str(WORK),
        "STUDY_TRACE_WEB_DIST": str(ROOT / "web" / "dist"),
        "STUDY_TRACE_ENV": "production",
        "STUDY_TRACE_PORT": "5280",
        "STUDY_ASSISTANT_WEB_URL": "http://127.0.0.1:5270",
        "STUDY_ASSISTANT_URL": "http://127.0.0.1:1/fake",
        "STUDY_TRACE_AI_API_KEY": "e2e-not-a-secret",
        "JOPLIN_TOKEN": "e2e-not-a-secret",
    }
)
sys.path.insert(0, str(ROOT))


def _task() -> dict:
    checkpoints = [
        {
            "id": "phase2-t0-01-cp01",
            "title": "先写预测",
            "practice": "不看答案独立写下预测",
            "evidence": "evidence/cp01.txt",
            "revision": 1,
            "supersedes": [],
            "evidence_schema": "green-evidence-v1",
        },
        {
            "id": "phase2-t0-01-cp02",
            "title": "运行并保存证据",
            "practice": "独立运行并解释观察结果",
            "evidence": "evidence/cp02.txt",
            "revision": 1,
            "supersedes": [],
            "evidence_schema": "green-evidence-v1",
        },
    ]
    return {
        "id": "phase2-t0-01",
        "milestone": "T0",
        "title": "隔离线程生命周期实验",
        "mode": "挑战",
        "track": "required",
        "source_section": "2.3 T0",
        "source_ref": "phase2-t0",
        "workdir": "~/work/e2e-lab",
        "theory": [
            {"topic_id": "topic-1", "title": "线程理论", "sections": ["目标小节"]}
        ],
        "theory_gate": {
            "required_sections": ["目标小节"],
            "verification": "exercise_or_oral",
            "oral_prompts": ["解释线程生命周期"],
        },
        "note_policy": {
            "personal": "joplin",
            "code_documents": [],
            "evidence_files": ["evidence/cp01.txt", "evidence/cp02.txt"],
        },
        "goal": "完成隔离测试任务",
        "outputs": ["main.c", "evidence/cp01.txt", "evidence/cp02.txt"],
        "steps": [item["title"] for item in checkpoints],
        "checkpoints": checkpoints,
        "observation": "只记录事实",
        "done": ["证据非空", "口述通过"],
        "aliases": ["E2E 任务"],
        "revision": 1,
        "supersedes": [],
        "verify_command": "./verify.sh",
    }


CATALOG = {
    "schema_version": 3,
    "catalog_revision": "2026-08-01-e2e",
    "phase": 2,
    "name": "E2E 阶段二",
    "source_document": "e2e.md",
    "assistant_plan_id": "plan-1",
    "rules": [],
    "weekly_target": {
        "minimum_done": 10,
        "maximum_done": 12,
        "count_only_confirmed_done": True,
        "reviews_count_toward_target": False,
    },
    "review_policy": {"interval_days": [1, 7, 30], "failure_action": "reinforcement"},
    "evidence_contract": {
        "schema": "green-evidence-v1",
        "required_fields": [
            "command",
            "exit_code",
            "prediction",
            "observation",
            "actual_result",
            "conclusion",
        ],
        "task_completion_requires": ["git_commit", "verify_command"],
    },
    "completion_contract": {
        "theory_gate": True,
        "practice": True,
        "nonempty_evidence_file": True,
        "confirmed_record": True,
        "manual_phase_advance": True,
    },
    "tasks": [_task()],
}
(PLAN / "phase2_tasks.json").write_text(
    json.dumps(CATALOG, ensure_ascii=False, indent=2), encoding="utf-8"
)

from study_trace import ai_checkin, joplin_api, storage, syllabus  # noqa: E402


storage.set_data_dir(DATA)

ASSISTANT_PLAN = {
    "id": "plan-1",
    "topics": [
        {
            "id": "topic-1",
            "title": "线程理论",
            "detailAvailable": True,
            "studied": True,
            "timeSpentSeconds": 120,
            "answeredExercises": 1,
            "correctExercises": 1,
            "incorrectExercises": 0,
            "weakPoints": [],
        }
    ],
}
syllabus.load_plan_with_diagnostic = lambda _plan_id: (ASSISTANT_PLAN, None)
ai_checkin._call_model = lambda _bundle, _config: {
    "outcome_summary": "E2E AI 草稿",
    "questions": ["E2E 理论问题"],
}

_notes: dict[str, dict] = {}


def _get_or_create(task: dict) -> dict:
    note = _notes.setdefault(
        task["id"],
        {"id": f"note-{task['id']}", "title": f"[{task['id']}] {task['title']}", "body": ""},
    )
    return dict(note)


joplin_api.get_or_create_task_note = _get_or_create
joplin_api.get_task_note = lambda note_id, task_id: (
    _get_or_create({"id": task_id, "title": "E2E"}) if note_id else None
)
joplin_api.open_note = lambda _note_id: True
joplin_api.append_confirmed = lambda note_id, markdown, *, confirmed: {
    "id": note_id,
    "body": markdown if confirmed else "",
}

from study_trace.application import local_actions  # noqa: E402
from study_trace.web_api.app import create_app  # noqa: E402
from study_trace.web_api.config import WebSettings  # noqa: E402


local_actions.webbrowser.open = lambda _url: True
local_actions._open_path = lambda _path: True


if __name__ == "__main__":
    import uvicorn

    settings = WebSettings.from_env()
    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        log_level="warning",
    )
