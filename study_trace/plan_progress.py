"""
学习计划进度管理 — 结构化学习计划 v7 数据

将 C:\\.a\\学习计划v7\\ 中的计划结构化为 data/plan_v7.json，
提供阶段批准、当前周次、负荷偏好和记录派生进度等 API。

权威边界：
  学习计划 v7 的阶段 Markdown 定义计划结构。
  data/plan_v7.json 只保存阶段人工批准、周次和负荷偏好。
  任务、检查点和阶段二进度从已确认的 study_log 记录派生。
  check_plan_mirror() 只读比较结构，不会自动覆盖任一来源。
"""

import json
import os
import re
from datetime import datetime, date
from pathlib import Path
from typing import Optional

_DATA_DIR_ENV = "STUDY_TRACE_DATA_DIR"


def _data_dir() -> Path:
    override = os.environ.get(_DATA_DIR_ENV)
    if override:
        return Path(override)
    return Path(__file__).resolve().parent.parent / "data"


DATA_DIR = _data_dir()
PLAN_FILE = DATA_DIR / "plan_v7.json"
PLAN_DIR = Path(r"C:\.a\学习计划v7")
LOAD_PREFERENCE_VALUES = {"low", "normal", "high"}
_PHASE_HEADING_RE = re.compile(r"^#\s*阶段\s*(\d+)\s*[：:]\s*(.+?)\s*$", re.MULTILINE)


def _normalized_phase_name(value: object) -> str:
    """Normalize harmless Markdown formatting before comparing phase names."""
    return re.sub(r"[\s*_`]+", "", str(value or ""))


def _load_phase_structure(source_dir: Path | str | None = None) -> list[dict]:
    """Load the status-free phase identity owned by the v7 Markdown files."""
    source = Path(source_dir) if source_dir is not None else PLAN_DIR
    if not source.is_dir():
        return []

    phases: list[dict] = []
    seen_ids: set[int] = set()
    for path in sorted(source.glob("[0-9][0-9]-*.md")):
        try:
            heading = _PHASE_HEADING_RE.search(path.read_text(encoding="utf-8"))
        except OSError:
            continue
        if not heading:
            continue
        phase_id = int(heading.group(1))
        if phase_id in seen_ids:
            continue
        seen_ids.add(phase_id)
        phases.append(
            {
                "id": phase_id,
                "name": heading.group(2).strip(),
                "file": path.name,
            }
        )
    return sorted(phases, key=lambda phase: phase["id"])


def check_plan_mirror(
    source_dir: Path | str | None = None,
    plan: dict | None = None,
) -> dict:
    """Read-only check that the local plan mirror still matches v7 Markdown.

    The Markdown phase files own phase IDs and names. ``plan_v7.json`` owns
    only manual approvals, week and load preference, so this function checks
    only the structure shared by both sources.
    """
    source = Path(source_dir) if source_dir is not None else PLAN_DIR
    mirror = plan if plan is not None else load_plan()
    checks: list[dict] = []

    def add_check(code: str, ok: bool, message: str, **details: object) -> None:
        checks.append({"code": code, "ok": ok, "message": message, **details})

    result = {
        "ok": False,
        "source_dir": str(source),
        "authority": {
            "phase_structure": "学习计划 v7 阶段 Markdown",
            "checkpoint_progress": "study_trace data/study_log.json（已确认记录派生）",
            "manual_facts": "study_trace data/plan_v7.json",
        },
        "checks": checks,
    }

    if not source.is_dir():
        add_check("source_directory", False, "学习计划 v7 目录不存在")
        return result

    phases = mirror.get("phases") if isinstance(mirror, dict) else None
    if not isinstance(phases, list):
        add_check("mirror_phases", False, "plan_v7.json 的 phases 必须是数组")
        return result

    mirror_by_id: dict[int, dict] = {}
    for phase in phases:
        phase_id = phase.get("id") if isinstance(phase, dict) else None
        if isinstance(phase_id, bool) or not isinstance(phase_id, int):
            add_check("mirror_phase_id", False, "镜像阶段缺少有效整数 id", phase=phase)
            continue
        if phase_id in mirror_by_id:
            add_check("mirror_phase_id", False, "镜像阶段 id 重复", phase_id=phase_id)
            continue
        mirror_by_id[phase_id] = phase

    source_by_id: dict[int, Path] = {}
    for path in sorted(source.glob("[0-9][0-9]-*.md")):
        try:
            heading = _PHASE_HEADING_RE.search(path.read_text(encoding="utf-8"))
        except OSError as error:
            add_check("source_phase_file", False, f"无法读取阶段 Markdown: {error}", path=str(path))
            continue
        if not heading:
            add_check("source_phase_heading", False, "阶段 Markdown 缺少一级阶段标题", path=str(path))
            continue
        phase_id = int(heading.group(1))
        if phase_id in source_by_id:
            add_check("source_phase_id", False, "阶段 Markdown 的阶段 id 重复", phase_id=phase_id, path=str(path))
            continue
        source_by_id[phase_id] = path

    for phase_id, path in sorted(source_by_id.items()):
        if phase_id not in mirror_by_id:
            add_check(
                "phase_missing_in_mirror", False, "阶段 Markdown 存在但本地镜像缺少该阶段",
                phase_id=phase_id, path=str(path),
            )

    mirror_current_phase = mirror.get("current_phase")
    if (
        isinstance(mirror_current_phase, bool)
        or not isinstance(mirror_current_phase, int)
        or mirror_current_phase not in mirror_by_id
    ):
        add_check(
            "mirror_current_phase", False, "本地镜像当前阶段不存在于 phases",
            mirror=mirror_current_phase,
        )

    for phase_id, phase in sorted(mirror_by_id.items()):
        source_file = phase.get("file")
        if not isinstance(source_file, str) or not source_file.strip():
            add_check("phase_file", False, "镜像阶段缺少源 Markdown 文件", phase_id=phase_id)
            continue

        path = source / source_file
        if not path.is_file():
            add_check(
                "phase_file", False, "镜像引用的阶段 Markdown 文件不存在",
                phase_id=phase_id, path=str(path),
            )
            continue

        try:
            text = path.read_text(encoding="utf-8")
        except OSError as error:
            add_check("phase_file", False, f"无法读取阶段 Markdown: {error}", phase_id=phase_id, path=str(path))
            continue

        heading = _PHASE_HEADING_RE.search(text)
        if not heading:
            add_check("phase_heading", False, "阶段 Markdown 缺少一级阶段标题", phase_id=phase_id, path=str(path))
            continue

        source_phase_id = int(heading.group(1))
        source_name = heading.group(2)
        if source_phase_id != phase_id:
            add_check(
                "phase_id", False, "阶段文件标题 id 与镜像不一致",
                mirror=phase_id, source=source_phase_id, path=str(path),
            )
        elif _normalized_phase_name(source_name) != _normalized_phase_name(phase.get("name")):
            add_check(
                "phase_name", False, "阶段文件标题名称与镜像不一致",
                phase_id=phase_id, mirror=phase.get("name"), source=source_name, path=str(path),
            )
        else:
            add_check("phase", True, "阶段文件与镜像一致", phase_id=phase_id, path=str(path))

    result["ok"] = bool(checks) and all(check["ok"] for check in checks)
    return result


def load_plan() -> dict:
    """合并 Markdown 阶段结构与窄化的本地人工事实，不执行写入。"""
    raw: dict = {}
    if PLAN_FILE.exists():
        with open(PLAN_FILE, encoding="utf-8") as f:
            loaded = json.load(f)
        if isinstance(loaded, dict):
            raw = loaded

    plan = _default_plan()
    phases = _load_phase_structure()
    approvals = _phase_approvals(raw)
    approval_history = _phase_approval_history(raw)
    phase_ids = {phase["id"] for phase in phases}
    if phase_ids:
        approvals = {
            phase_id: approved_at
            for phase_id, approved_at in approvals.items()
            if phase_id in phase_ids
        }
    activations = _phase_activations(raw)
    current_week = raw.get("current_week", 1)
    if isinstance(current_week, bool) or not isinstance(current_week, int) or current_week <= 0:
        current_week = 1
    load_preference = raw.get("load_preference", "normal")
    if load_preference not in LOAD_PREFERENCE_VALUES:
        load_preference = "normal"

    current_phase = next(
        (phase["id"] for phase in phases if phase["id"] not in approvals),
        phases[-1]["id"] if phases else None,
    )
    plan.update(
        {
            "phases": phases,
            "phase_approvals": {
                str(phase_id): approved_at
                for phase_id, approved_at in sorted(approvals.items())
            },
            "phase_approval_history": {
                str(phase_id): values
                for phase_id, values in sorted(approval_history.items())
            },
            "phase_activations": {
                str(phase_id): activated_at
                for phase_id, activated_at in sorted(activations.items())
            },
            "current_phase": current_phase,
            "current_week": current_week,
            "load_preference": load_preference,
        }
    )
    return plan


def save_plan(plan: dict):
    """只保存阶段人工批准、当前周次和非分钟制负荷偏好。"""
    approvals = {
        str(phase_id): approved_at
        for phase_id, approved_at in sorted(_phase_approvals(plan).items())
    }
    approval_history = {
        str(phase_id): values
        for phase_id, values in sorted(_phase_approval_history(plan).items())
    }
    activations = {
        str(phase_id): activated_at
        for phase_id, activated_at in sorted(_phase_activations(plan).items())
    }
    current_week = plan.get("current_week", 1)
    if isinstance(current_week, bool) or not isinstance(current_week, int) or current_week <= 0:
        current_week = 1
    load_preference = plan.get("load_preference", "normal")
    if load_preference not in LOAD_PREFERENCE_VALUES:
        load_preference = "normal"
    manual_facts = {
        "phase_approvals": approvals,
        "phase_approval_history": approval_history,
        "phase_activations": activations,
        "current_week": current_week,
        "load_preference": load_preference,
    }
    PLAN_FILE.parent.mkdir(parents=True, exist_ok=True)
    # 先写备份再原子替换，保证中断不丢全部数据
    data = json.dumps(manual_facts, ensure_ascii=False, indent=2)
    tmp = PLAN_FILE.with_suffix(f".tmp.{os.getpid()}")
    tmp.write_text(data, encoding="utf-8")
    try:
        with tmp.open("rb") as f:
            os.fsync(f.fileno())
    except OSError:
        pass
    bak = PLAN_FILE.with_suffix(".json.bak")
    had_previous = PLAN_FILE.exists()
    try:
        import shutil
        if had_previous:
            shutil.copy2(PLAN_FILE, bak)
    except OSError:
        pass
    tmp.replace(PLAN_FILE)
    if not had_previous:
        try:
            import shutil
            shutil.copy2(PLAN_FILE, bak)
        except OSError:
            pass


def _default_plan() -> dict:
    """返回供只读调用使用的默认计划结构。"""
    return {
        "plan_version": "v7",
        "name": "嵌入式 Linux 用户态网络软件开发学习计划 v7",
        "start_date": str(date.today()),
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total_effective_weeks": "12~16",
        "current_phase": 0,
        "current_week": 1,
        "phase_approvals": {},
        "phase_approval_history": {},
        "phase_activations": {},
        "load_preference": "normal",
        "phases": [],
        "weekly_load": {},
        "daily_load_levels": {},
        "milestones": []
    }


def _phase_approvals(plan: dict) -> dict[int, str]:
    raw = plan.get("phase_approvals")
    approvals: dict[int, str] = {}
    if isinstance(raw, dict):
        for phase_id, approved_at in raw.items():
            try:
                normalized_id = int(phase_id)
            except (TypeError, ValueError):
                continue
            if isinstance(approved_at, str) and approved_at:
                approvals[normalized_id] = approved_at

    # Read-only compatibility for existing plan_v7.json files. New writes use
    # phase_approvals and never mutate per-phase status/checklist/progress.
    if not isinstance(raw, dict):
        for phase in plan.get("phases", []):
            if phase.get("status") == "completed":
                approvals[int(phase["id"])] = str(
                    phase.get("completed_at") or "legacy-approved"
                )
    return approvals


def _phase_approval_history(plan: dict) -> dict[int, list[str]]:
    raw = plan.get("phase_approval_history")
    history: dict[int, list[str]] = {}
    if not isinstance(raw, dict):
        return history
    for phase_id, values in raw.items():
        try:
            normalized_id = int(phase_id)
        except (TypeError, ValueError):
            continue
        if not isinstance(values, list):
            continue
        normalized = [value for value in values if isinstance(value, str) and value]
        if normalized:
            history[normalized_id] = normalized
    return history


def _phase_activations(plan: dict) -> dict[int, str]:
    raw = plan.get("phase_activations")
    activations: dict[int, str] = {}
    if not isinstance(raw, dict):
        return activations
    for phase_id, activated_at in raw.items():
        try:
            normalized_id = int(phase_id)
        except (TypeError, ValueError):
            continue
        if isinstance(activated_at, str) and activated_at:
            activations[normalized_id] = activated_at
    return activations


def _phase_two_record_progress(records: list[dict], catalog: dict | None) -> dict:
    if not isinstance(catalog, dict):
        return {"tasks_done": 0, "tasks_total": 0, "checkpoints_done": 0, "checkpoints_total": 0, "complete": False}
    from study_trace import execution, review

    if catalog.get("schema_version") == 4:
        task_states = [
            execution.project_task_state(task, records)
            for task in catalog.get("tasks", [])
            if isinstance(task, dict)
        ]
        state_by_id = {state["task_id"]: state for state in task_states}
        task_statuses: dict[str, str] = {}
        required_states: list[dict] = []
        for task in catalog.get("tasks", []):
            if not isinstance(task, dict) or not task.get("id"):
                continue
            state = state_by_id.get(str(task["id"]), {})
            if task.get("execution_model") == "task-capability-v1":
                status = str(state.get("practice_state") or "unverified")
            elif state.get("complete"):
                status = "done"
            elif state.get("completed_checkpoint_ids"):
                status = "partial"
            else:
                status = "unverified"
            task_statuses[str(task["id"])] = status
            if task.get("track", "required") == "required":
                required_states.append(state)
        review_queue = review.project_review_queue(
            records,
            catalog.get("review_policy", {}),
            date.today(),
            current_task_revisions={
                str(task["id"]): task["revision"]
                for task in catalog.get("tasks", [])
                if isinstance(task, dict) and task.get("id")
            },
        )
        tasks_done = sum(bool(state.get("complete")) for state in required_states)
        return {
            "tasks": task_statuses,
            "task_states": state_by_id,
            "tasks_done": tasks_done,
            "tasks_total": len(required_states),
            "complete": bool(required_states) and tasks_done == len(required_states),
            "unresolved_reinforcements": sum(
                item.get("kind") == "reinforcement" for item in review_queue
            ),
            "active_phase_exit_model": str(
                (catalog.get("phase_exit_policy") or {}).get("active_model") or ""
            ),
        }

    return execution.track_progress(catalog.get("tasks", []), records, track="required")


def get_plan_progress(
    *, records: list[dict] | None = None, catalog: dict | None = None
) -> dict:
    """投影当前计划进度；不读取 checklist/status/progress 作为完成事实。"""
    from study_trace.audit_events import effective_records

    plan = load_plan()
    phases = sorted(plan.get("phases", []), key=lambda phase: phase.get("id", 0))
    current_week = plan.get("current_week", 1)
    approvals = _phase_approvals(plan)

    if records is None:
        from study_trace.storage import load_all

        records = load_all()
    records = effective_records(records)
    if catalog is None:
        try:
            from study_trace.daily_plan import load_catalog

            catalog = load_catalog()
        except (OSError, ValueError):
            catalog = None

    current_phase = next(
        (phase for phase in phases if phase.get("id") not in approvals),
        phases[-1] if phases else None,
    )
    legacy_current = plan.get("current_phase")
    if not approvals and any(phase.get("id") == legacy_current for phase in phases):
        current_phase = next(phase for phase in phases if phase.get("id") == legacy_current)

    latest_revocations: dict[int, str] = {}
    for record in records:
        if not record.get("completion_revoked"):
            continue
        phase_id = phase_id_from_task(str(record.get("task_id") or ""))
        revoked_at = str(record.get("completion_revoked_at") or "")
        if (
            phase_id in approvals
            and revoked_at > latest_revocations.get(phase_id, "")
        ):
            latest_revocations[phase_id] = revoked_at
    revoked_phase_ids = {
        phase_id
        for phase_id, revoked_at in latest_revocations.items()
        if str(approvals.get(phase_id) or "") <= revoked_at
    }
    if revoked_phase_ids:
        current_phase = next(
            (phase for phase in phases if phase.get("id") in revoked_phase_ids),
            current_phase,
        )

    phase_two = _phase_two_record_progress(records, catalog)
    runtime_v4 = isinstance(catalog, dict) and catalog.get("schema_version") == 4
    weekly_checkpoints = None
    if not runtime_v4:
        from study_trace.learning_progress import (
            DEFAULT_WEEKLY_TARGET,
            weekly_checkpoint_progress,
        )

        weekly_policy = (
            catalog.get("weekly_target")
            if isinstance(catalog, dict) and isinstance(catalog.get("weekly_target"), dict)
            else DEFAULT_WEEKLY_TARGET
        )
        weekly_checkpoints = weekly_checkpoint_progress(
            records, date.today(), weekly_policy
        )
    current_phase_id = current_phase.get("id") if current_phase else None
    if runtime_v4:
        phase_two["manual_approval"] = 2 in approvals
    reapproval_required = current_phase_id in revoked_phase_ids
    if reapproval_required:
        current_status = "reapproval_required"
        current_progress = None if runtime_v4 else 0
    elif current_phase_id in approvals:
        current_status = "approved"
        current_progress = None if runtime_v4 else 100
    elif current_phase_id == 2:
        current_status = "awaiting_approval" if phase_two["complete"] else "in_progress"
        if runtime_v4:
            current_progress = None
        else:
            total = phase_two["checkpoints_total"]
            current_progress = int(phase_two["checkpoints_done"] / total * 100) if total else 0
    else:
        current_status = "in_progress"
        current_progress = None if runtime_v4 else 0

    total_phases = len(phases)
    completed_phases = sum(phase.get("id") in approvals for phase in phases)
    overall_progress = int(completed_phases / total_phases * 100) if total_phases else 0

    # 本周负荷目标
    weekly_load = plan.get("weekly_load", {})
    load_key = _get_week_load_key(current_week)
    current_load = weekly_load.get(load_key, weekly_load.get("stable_week", {}))

    # 里程碑
    milestones = plan.get("milestones", [])
    activations = _phase_activations(plan)
    job_search_active = 2 in approvals and 6 in activations and not reapproval_required
    upcoming_milestones = [
        m for m in milestones
        if (
            isinstance(m.get("week"), (int, float))
            and m["week"] >= current_week
            and (job_search_active or not m.get("requires_job_search_activation", False))
        )
    ][:3]

    result = {
        "plan_version": plan.get("plan_version"),
        "plan_name": plan.get("name"),
        "start_date": plan.get("start_date"),
        "current_week": current_week,
        "current_phase": {
            "id": current_phase["id"] if current_phase else None,
            "name": current_phase["name"] if current_phase else None,
            "status": current_status,
            "progress": current_progress,
            "approved_at": approvals.get(current_phase_id),
            "exit_criteria": current_phase.get("exit_criteria") if current_phase else [],
        } if current_phase else None,
        "overall_progress": overall_progress,
        "completed_phases": completed_phases,
        "total_phases": total_phases,
        "weekly_load_target": current_load,
        "load_preference": plan.get("load_preference", "normal"),
        "phase_approvals": approvals,
        "phase_approval_history": {
            str(phase_id): values
            for phase_id, values in sorted(_phase_approval_history(plan).items())
        },
        "phase_activations": activations,
        "reapproval_required": reapproval_required,
        "phase_two": phase_two,
        "job_search_active": job_search_active,
        "upcoming_milestones": upcoming_milestones,
        "daily_load_levels": plan.get("daily_load_levels", {}),
    }
    if weekly_checkpoints is not None:
        result["weekly_checkpoints"] = weekly_checkpoints
    return result


def phase_id_from_task(task_id: str) -> int | None:
    """Keep phase-reapproval effects tied to stable phase-two task IDs."""
    return 2 if task_id.startswith("phase2-") or task_id.startswith("phase-2") else None


def get_phase(phase_id: int) -> Optional[dict]:
    """按 ID 获取阶段信息"""
    plan = load_plan()
    for p in plan.get("phases", []):
        if p["id"] == phase_id:
            return p
    return None


def approve_phase(
    phase_id: int,
    *,
    approved: bool = True,
    records: list[dict] | None = None,
    catalog: dict | None = None,
) -> bool:
    """显式记录或撤销阶段人工批准，不自动推进其他阶段。"""
    if isinstance(phase_id, bool) or not isinstance(phase_id, int):
        return False
    plan = load_plan()
    if not any(phase.get("id") == phase_id for phase in plan.get("phases", [])):
        return False
    approvals = {
        str(key): value for key, value in _phase_approvals(plan).items()
    }
    if approved:
        prior_ids = sorted(
            phase["id"]
            for phase in plan.get("phases", [])
            if phase.get("id") < phase_id
        )
        if any(str(prior_id) not in approvals for prior_id in prior_ids):
            return False
        if phase_id == 2:
            if records is None:
                from study_trace.storage import load_all

                records = load_all()
            if catalog is None:
                try:
                    from study_trace.daily_plan import load_catalog

                    catalog = load_catalog()
                except (OSError, ValueError):
                    return False
            if not _phase_two_record_progress(records, catalog)["complete"]:
                return False
        progress = get_plan_progress(records=records, catalog=catalog)
        current = progress.get("current_phase") or {}
        if (
            current.get("id") == phase_id
            and current.get("status") == "reapproval_required"
            and str(phase_id) in approvals
        ):
            history = {
                str(key): list(values)
                for key, values in _phase_approval_history(plan).items()
            }
            history.setdefault(str(phase_id), []).append(approvals[str(phase_id)])
            plan["phase_approval_history"] = history
        approvals[str(phase_id)] = datetime.now().astimezone().isoformat()
    else:
        approvals.pop(str(phase_id), None)
    plan["phase_approvals"] = approvals
    save_plan(plan)
    return True


def activate_phase(phase_id: int, *, active: bool = True) -> bool:
    """Record the explicit phase-six switch that enables internship search."""
    if phase_id != 6 or not isinstance(active, bool):
        return False
    plan = load_plan()
    if 2 not in _phase_approvals(plan) and active:
        return False
    if active and get_plan_progress().get("reapproval_required"):
        return False
    activations = {
        str(key): value for key, value in _phase_activations(plan).items()
    }
    if active:
        activations[str(phase_id)] = str(date.today())
    else:
        activations.pop(str(phase_id), None)
    plan["phase_activations"] = activations
    save_plan(plan)
    return True


def set_load_preference(preference: str) -> bool:
    """保存 low/normal/high 负荷偏好；不改变任务顺序或完成事实。"""
    if preference not in LOAD_PREFERENCE_VALUES:
        return False
    plan = load_plan()
    plan["load_preference"] = preference
    save_plan(plan)
    return True


def advance_week():
    """推进到下一周（手动调用，当前无自动调度机制）"""
    plan = load_plan()
    plan["current_week"] = plan.get("current_week", 1) + 1
    save_plan(plan)


def set_current_week(week: int):
    """手动设置当前周次"""
    if isinstance(week, bool) or not isinstance(week, int) or week <= 0:
        return False
    plan = load_plan()
    plan["current_week"] = week
    save_plan(plan)
    return True


def _get_week_load_key(week: int) -> str:
    """根据周次返回对应的负荷 key"""
    if week <= 1:
        return "startup_week1"
    elif week == 2:
        return "startup_week2"
    else:
        return "stable_week"


def format_plan_summary(progress: dict | None = None) -> str:
    """格式化输出当前计划摘要（供 analyze.report 使用）"""
    progress = get_plan_progress() if progress is None else progress
    if not progress or not progress.get("current_phase"):
        return "📋 学习计划：未加载"

    phase = progress["current_phase"]
    load = progress.get("weekly_load_target", {})
    milestones = progress.get("upcoming_milestones", [])

    progress_label = (
        "离散状态"
        if phase.get("progress") is None
        else f"{phase['progress']}%"
    )
    lines = [
        f"━━━ 📋 学习计划 {progress['plan_version']} ━━━",
        f"阶段 {phase['id']}：{phase['name']}",
        f"进度：{progress_label}  |  状态：{_status_emoji(phase['status'])} {phase['status']}",
        f"总体：{progress['completed_phases']}/{progress['total_phases']} 阶段完成（{progress['overall_progress']}%）",
        f"周次：第 {progress['current_week']} 周",
    ]

    if load:
        min_b = load.get("min_blocks", "?")
        max_b = load.get("max_blocks", "?")
        lines.append(f"本周目标：{min_b}~{max_b} 块 / 周")

    if phase.get("id") == 2:
        phase_two = progress.get("phase_two", {})
        if "tasks" in phase_two:
            lines.extend(
                [
                    f"阶段二任务：{phase_two.get('tasks_done', 0)}/"
                    f"{phase_two.get('tasks_total', 0)}（离散状态）",
                    f"未解决强化：{phase_two.get('unresolved_reinforcements', 0)}",
                ]
            )
        else:
            lines.append(
                f"阶段二检查点：{phase_two.get('checkpoints_done', 0)}/"
                f"{phase_two.get('checkpoints_total', 0)}（来自已确认记录）"
            )

    # 即将到来的里程碑
    if milestones:
        lines.append(f"即将到来：")
        for m in milestones[:2]:
            w = m.get("week", m.get("week_hint", "?"))
            lines.append(f"  · 第{w}周：{m.get('event', '')}")

    return "\n".join(lines)


def _status_emoji(status: str) -> str:
    mapping = {
        "approved": "✅",
        "awaiting_approval": "📝",
        "in_progress": "🔄",
        "not_started": "⏳",
    }
    return mapping.get(status, "❓")


def get_report_section(days: int = 7) -> str:
    """生成学习报告中的计划进度章节"""
    plan = load_plan()
    progress = get_plan_progress()
    if not progress or not progress.get("current_phase"):
        return ""

    phase = progress["current_phase"]
    phase_detail = get_phase(phase.get("id")) if phase.get("id") is not None else None

    lines = [
        "## 📋 学习计划进度",
        "",
        f"**{plan.get('name', '')}**",
        f"第 {progress.get('current_week', 1)} 周 · 总体进度 {progress.get('overall_progress', 0)}%",
        "",
        f"### 当前阶段：{phase.get('name', '')} ({_status_emoji(phase.get('status', ''))})",
    ]

    if phase.get("id") == 2:
        phase_two = progress.get("phase_two", {})
        lines.extend(["", "**已确认记录派生：**"])
        lines.append(
            f"- 必修任务：{phase_two.get('tasks_done', 0)}/{phase_two.get('tasks_total', 0)}"
        )
        if "tasks" in phase_two:
            lines.extend(
                [
                    f"- 未解决强化：{phase_two.get('unresolved_reinforcements', 0)}",
                    f"- 退出模型：{phase_two.get('active_phase_exit_model') or '未声明'}",
                    f"- 人工批准：{'是' if phase_two.get('manual_approval') else '否'}",
                ]
            )
        else:
            lines.append(
                f"- 检查点：{phase_two.get('checkpoints_done', 0)}/"
                f"{phase_two.get('checkpoints_total', 0)}"
            )

    # 退出标准
    if phase_detail and phase_detail.get("exit_criteria"):
        lines.append("")
        lines.append("**退出条件：**")
        for ec in phase_detail["exit_criteria"]:
            lines.append(f"- {ec}")

    # 里程碑
    milestones = progress.get("upcoming_milestones", [])
    if milestones:
        lines.append("")
        lines.append("**即将到来的里程碑：**")
        for m in milestones[:3]:
            w = m.get("week", m.get("week_hint", "?"))
            lines.append(f"- 第{w}：{m.get('event', '')}")

    # 每日负荷参考
    load_levels = progress.get("daily_load_levels", {})
    if load_levels:
        lines.append("")
        lines.append("**每日负荷参考：**")
        for key, lvl in load_levels.items():
            lines.append(f"- {lvl.get('name', key)}：{lvl.get('blocks', '?')} 块 — {lvl.get('when', '')}")

    return "\n".join(lines)


def export_plan_markdown() -> str:
    """将 plan_v7.json 导出为 Markdown 概览

    plan_v7.json 是阶段结构与人工事实的本地镜像；任务进度在导出时从确认
    记录派生。不用于反向写回学习计划 v7 Markdown。
    """
    plan = load_plan()
    lines = [
        f"# {plan.get('name', '学习计划')}",
        "",
        f"> 版本：{plan.get('plan_version', '?')} · "
        f"更新：{plan.get('updated_at', '?')} · "
        f"预估：{plan.get('total_effective_weeks', '?')} 周",
        "",
    ]

    # 当前进度
    progress = get_plan_progress()
    if progress:
        phase = progress.get("current_phase", {})
        phase_label = f"阶段 {phase.get('id', '?')} — {phase.get('name', '?')}" if phase else "?"
        lines.extend([
            "## 当前进度",
            "",
            f"- **当前阶段**：{phase_label}",
            f"- **总体进度**：{progress.get('completed_phases', 0)}/"
            f"{progress.get('total_phases', 0)} 阶段完成（{progress.get('overall_progress', 0)}%）",
            f"- **当前周次**：第 {progress.get('current_week', 1)} 周",
            "",
        ])

    # 各阶段（批准事实来自 phase_approvals，不读取旧 status/progress/checklist）
    phases = plan.get("phases", [])
    if phases:
        lines.append("## 阶段概览")
        lines.append("")
        approvals = progress.get("phase_approvals", {})
        current_phase_id = (progress.get("current_phase") or {}).get("id")
        for p in phases:
            phase_id = p.get("id")
            status_icon = "✅" if phase_id in approvals else "🔄" if phase_id == current_phase_id else "⏳"
            est = p.get("estimated_time", "?")
            output = p.get("core_output", "")
            lines.append(f"### {status_icon} 阶段 {p['id']}：{p['name']}")
            lines.append("")
            lines.append(f"- 预估时间：{est}")
            if output:
                lines.append(f"- 核心产出：{output}")
            if phase_id in approvals:
                lines.append(f"- 人工批准：{approvals[phase_id]}")
            elif phase_id == 2:
                phase_two = progress.get("phase_two", {})
                if "tasks" in phase_two:
                    lines.extend(
                        [
                            f"- 已确认任务：{phase_two.get('tasks_done', 0)}/"
                            f"{phase_two.get('tasks_total', 0)}",
                            f"- 未解决强化：{phase_two.get('unresolved_reinforcements', 0)}",
                        ]
                    )
                else:
                    lines.append(
                        f"- 已确认检查点：{phase_two.get('checkpoints_done', 0)}/"
                        f"{phase_two.get('checkpoints_total', 0)}"
                    )
            lines.append("")

            # 交付物
            deliverables = p.get("deliverables", [])
            if deliverables:
                lines.append("**交付物：**")
                for d in deliverables:
                    lines.append(f"- {d}")
                lines.append("")

            # 退出条件
            exit_criteria = p.get("exit_criteria", [])
            if exit_criteria:
                lines.append("**退出条件：**")
                for ec in exit_criteria:
                    lines.append(f"- {ec}")
                lines.append("")

    # 里程碑
    milestones = plan.get("milestones", [])
    if milestones:
        lines.append("## 里程碑")
        lines.append("")
        for m in milestones:
            w = m.get("week", m.get("week_hint", "?"))
            lines.append(f"- {w}：{m.get('event', '')}")
        lines.append("")

    return "\n".join(lines)
