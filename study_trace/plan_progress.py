"""
学习计划进度管理 — 结构化学习计划 v7 数据

将 C:\\.a\\学习计划v7\\ 中的计划结构化为 data/plan_v7.json，
提供阶段进度跟踪、checklist 管理、当前阶段/周次判定等 API。

数据流向：
  load_plan() ← data/plan_v7.json
  → get_plan_progress() → analyze.py status/weekly/report 使用
  → update_phase_status() / complete_phase() / update_checklist()  写入
"""

import json
import os
from datetime import datetime, date
from pathlib import Path
from typing import Optional

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PLAN_FILE = DATA_DIR / "plan_v7.json"
PLAN_DIR = Path(r"C:\.a\学习计划v7")
PHASE_STATUS_VALUES = {"not_started", "in_progress", "completed"}


def load_plan() -> dict:
    """加载学习计划结构化数据，不因读取缺失文件而写入默认值。"""
    if not PLAN_FILE.exists():
        return _default_plan()
    with open(PLAN_FILE, encoding="utf-8") as f:
        return json.load(f)


def save_plan(plan: dict):
    """保存学习计划数据（原子写入 + 自动备份）"""
    plan["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    PLAN_FILE.parent.mkdir(parents=True, exist_ok=True)
    # 先写备份再原子替换，保证中断不丢全部数据
    data = json.dumps(plan, ensure_ascii=False, indent=2)
    tmp = PLAN_FILE.with_suffix(f".tmp.{os.getpid()}")
    tmp.write_text(data, encoding="utf-8")
    try:
        with tmp.open("rb") as f:
            os.fsync(f.fileno())
    except OSError:
        pass
    tmp.replace(PLAN_FILE)
    # 写入成功后创建备份
    bak = PLAN_FILE.with_suffix(".json.bak")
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
        "phases": [],
        "weekly_load": {},
        "daily_load_levels": {},
        "milestones": []
    }


def get_plan_progress() -> dict:
    """获取当前计划进度（供 analyze.status 输出使用）"""
    plan = load_plan()
    phases = plan.get("phases", [])
    current_phase_id = plan.get("current_phase", 0)
    current_week = plan.get("current_week", 1)

    # 当前阶段信息
    current_phase = None
    for p in phases:
        if p["id"] == current_phase_id:
            current_phase = p
            break
    if current_phase is None and phases:
        # 按 ID 搜索而非按索引（phase_id 可能不连续，如 [1, 3, 5]）
        for p in phases:
            if p["id"] == current_phase_id:
                current_phase = p
                break

    # 总体进度
    total_phases = len(phases)
    completed_phases = sum(1 for p in phases if p.get("status") == "completed")
    overall_progress = int((completed_phases / total_phases * 100)) if total_phases > 0 else 0

    # 本周负荷目标
    weekly_load = plan.get("weekly_load", {})
    load_key = _get_week_load_key(current_week)
    current_load = weekly_load.get(load_key, weekly_load.get("stable_week", {}))

    # 里程碑
    milestones = plan.get("milestones", [])
    upcoming_milestones = [
        m for m in milestones
        if isinstance(m.get("week"), (int, float)) and m["week"] >= current_week
    ][:3]

    return {
        "plan_version": plan.get("plan_version"),
        "plan_name": plan.get("name"),
        "start_date": plan.get("start_date"),
        "current_week": current_week,
        "current_phase": {
            "id": current_phase["id"] if current_phase else None,
            "name": current_phase["name"] if current_phase else None,
            "status": current_phase.get("status") if current_phase else None,
            "progress": current_phase.get("progress", 0),
            "checklist_done": sum(1 for c in (current_phase.get("checklist") or []) if c.get("done")),
            "checklist_total": len(current_phase.get("checklist") or []),
            "exit_criteria": current_phase.get("exit_criteria") if current_phase else [],
        } if current_phase else None,
        "overall_progress": overall_progress,
        "completed_phases": completed_phases,
        "total_phases": total_phases,
        "weekly_load_target": current_load,
        "upcoming_milestones": upcoming_milestones,
        "daily_load_levels": plan.get("daily_load_levels", {}),
    }


def get_phase(phase_id: int) -> Optional[dict]:
    """按 ID 获取阶段信息"""
    plan = load_plan()
    for p in plan.get("phases", []):
        if p["id"] == phase_id:
            return p
    return None


def update_checklist(phase_id: int, item_index: int, done: bool = True):
    """更新某阶段的 checklist 项状态"""
    plan = load_plan()
    for p in plan.get("phases", []):
        if p["id"] == phase_id:
            checklist = p.get("checklist", [])
            if 0 <= item_index < len(checklist):
                checklist[item_index]["done"] = done
                if done:
                    checklist[item_index]["done_at"] = str(date.today())
                elif "done_at" in checklist[item_index]:
                    del checklist[item_index]["done_at"]
                # 重新计算进度
                done_count = sum(1 for c in checklist if c.get("done"))
                p["progress"] = int(done_count / len(checklist) * 100) if checklist else 0
                save_plan(plan)
                return True
    return False


def update_phase_status(phase_id: int, status: str):
    """更新阶段状态：not_started / in_progress / completed"""
    if status not in PHASE_STATUS_VALUES:
        return False
    plan = load_plan()
    for p in plan.get("phases", []):
        if p["id"] == phase_id:
            p["status"] = status
            if status == "completed" and not p.get("completed_at"):
                p["completed_at"] = str(date.today())
            save_plan(plan)
            return True
    return False


def complete_phase(phase_id: int):
    """标记阶段完成，如果还有下一阶段则自动推进

    不变量：完成阶段时自动标记所有 checklist 项为完成，确保进度 100%。
    """
    plan = load_plan()
    for p in plan.get("phases", []):
        if p["id"] == phase_id:
            p["status"] = "completed"
            p["completed_at"] = str(date.today())
            # 维护不变量：完成阶段时，所有 checklist 都标记为完成
            for item in p.get("checklist", []):
                item["done"] = True
                item["done_at"] = str(date.today())
            # 自动推进到下一个 not_started 阶段（不假设 ID 连续）
            next_candidates = sorted(
                [p for p in plan.get("phases", [])
                 if p.get("status") == "not_started" and p["id"] > phase_id],
                key=lambda p: p["id"]
            )
            if next_candidates:
                next_p = next_candidates[0]
                next_p["status"] = "in_progress"
                plan["current_phase"] = next_p["id"]
            save_plan(plan)
            return True
    return False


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


def format_plan_summary() -> str:
    """格式化输出当前计划摘要（供 analyze.report 使用）"""
    progress = get_plan_progress()
    if not progress or not progress.get("current_phase"):
        return "📋 学习计划：未加载"

    phase = progress["current_phase"]
    load = progress.get("weekly_load_target", {})
    milestones = progress.get("upcoming_milestones", [])

    lines = [
        f"━━━ 📋 学习计划 {progress['plan_version']} ━━━",
        f"阶段 {phase['id']}：{phase['name']}",
        f"进度：{phase['progress']}%  |  状态：{_status_emoji(phase['status'])} {phase['status']}",
        f"总体：{progress['completed_phases']}/{progress['total_phases']} 阶段完成（{progress['overall_progress']}%）",
        f"周次：第 {progress['current_week']} 周",
    ]

    if load:
        min_b = load.get("min_blocks", "?")
        max_b = load.get("max_blocks", "?")
        lines.append(f"本周目标：{min_b}~{max_b} 块 / 周")

    # 当前阶段 checklist
    done = phase.get("checklist_done", 0)
    total = phase.get("checklist_total", 0)
    if total > 0:
        lines.append(f"Checklist：{done}/{total} ✅")

    # 即将到来的里程碑
    if milestones:
        lines.append(f"即将到来：")
        for m in milestones[:2]:
            w = m.get("week", m.get("week_hint", "?"))
            lines.append(f"  · 第{w}周：{m.get('event', '')}")

    return "\n".join(lines)


def _status_emoji(status: str) -> str:
    mapping = {
        "completed": "✅",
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

    # 阶段 checklist
    if phase_detail and phase_detail.get("checklist"):
        lines.append("")
        lines.append("| 检查项 | 状态 |")
        lines.append("|--------|------|")
        for i, item in enumerate(phase_detail["checklist"]):
            icon = "✅" if item.get("done") else "⬜"
            lines.append(f"| {item['text']} | {icon} |")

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

    plan_v7.json 作为主数据源，这个函数生成人类可读的 Markdown 版本，
    方便查看和存档。不用于反向写回 Markdown 计划文件。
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

    # 各阶段
    phases = plan.get("phases", [])
    if phases:
        lines.append("## 阶段概览")
        lines.append("")
        for p in phases:
            status_icon = {"completed": "✅", "in_progress": "🔄", "not_started": "⏳"}.get(
                p.get("status", ""), "❓"
            )
            est = p.get("estimated_time", "?")
            output = p.get("core_output", "")
            lines.append(f"### {status_icon} 阶段 {p['id']}：{p['name']}")
            lines.append("")
            lines.append(f"- 预估时间：{est}")
            if output:
                lines.append(f"- 核心产出：{output}")
            lines.append(f"- 进度：{p.get('progress', 0)}%")
            lines.append("")

            # Checklist
            cl = p.get("checklist", [])
            if cl:
                lines.append("| 检查项 | 状态 |")
                lines.append("|--------|------|")
                for item in cl:
                    icon = "✅" if item.get("done") else "⬜"
                    lines.append(f"| {item['text']} | {icon} |")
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
