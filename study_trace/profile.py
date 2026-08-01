"""
study_trace.profile - 用户画像缺口检测与追问生成

核心思想（来自文档"AI分析与用户画像构建"）：
  不要过度猜测用户——识别画像中缺少的信息，生成有针对性的追问，
  通过多轮对话逐步完善用户画像。

数据源：
  - study_trace 学习记录（data/study_log.json）
  - study-assistant 规范化理论数据（通过 syllabus 的 HTTP 适配器）
  - 学习基线（.reasonix/learning-baseline.md）
  - 画像状态（.reasonix/profile-state.json）

使用方法（AI 分析时调用）：
  from study_trace.profile import detect_gaps, format_gaps
  gaps = detect_gaps()
  print(format_gaps(gaps))  # 输出待追问列表
"""

from __future__ import annotations
import json
import os
import datetime
from pathlib import Path

_BASE = Path(__file__).parent.parent
_DATA_DIR_ENV = "STUDY_TRACE_DATA_DIR"
_PROFILE_STATE_ENV = "STUDY_TRACE_PROFILE_STATE_FILE"


def _default_profile_state_file() -> Path:
    """解析默认画像状态路径，显式配置优先于运行时数据目录。"""
    explicit_path = os.environ.get(_PROFILE_STATE_ENV)
    if explicit_path:
        return Path(explicit_path)

    data_dir = os.environ.get(_DATA_DIR_ENV)
    if data_dir:
        return Path(data_dir).parent / ".reasonix" / "profile-state.json"
    return _BASE / ".reasonix" / "profile-state.json"


PROFILE_STATE_FILE = _default_profile_state_file()


def set_profile_state_file(path: Path | str | None) -> None:
    """注入画像状态文件路径；传入 ``None`` 时恢复默认解析规则。"""
    global PROFILE_STATE_FILE
    PROFILE_STATE_FILE = Path(path) if path is not None else _default_profile_state_file()


# ── 画像维度定义 ────────────────────────────────────

# 每个维度包含：缺口ID、描述、检测函数、追问模板
PROFILE_DIMENSIONS = [
    {
        "id": "learning_goal",
        "label": "学习目标",
        "description": "用户的具体学习目标和时间线",
        "question": "你当前最主要的学习目标是什么？希望在什么时间前达到什么水平？（比如：3个月内掌握多进程/epoll，找到实习）",
    },
    {
        "id": "daily_constraint",
        "label": "每日约束",
        "description": "每天可用的固定学习时段和限制",
        "question": "你每天大概有哪些固定时间段可以学习？有哪些事会打断你（课业、项目、其他）？",
    },
    {
        "id": "weakness_cluster",
        "label": "薄弱知识点聚类",
        "description": "从卡点和困惑中识别的系统性薄弱环节",
        "question": "我注意到你在一些知识点上反复卡住。你觉得主要原因是什么？是基础概念不清，还是练习不够？",
    },
    {
        "id": "learning_style_preference",
        "label": "学习风格偏好",
        "description": "更喜欢什么类型的学习材料",
        "question": "你更喜欢哪种学习方式？比如：看视频、读文档、跟敲代码、自己动手做小项目？",
    },
    {
        "id": "motivation_pattern",
        "label": "动力模式",
        "description": "什么情况下学习动力高/低",
        "question": "回顾最近一周，你什么时候感觉学得最有动力？什么时候最不想学？",
    },
    {
        "id": "interview_timeline",
        "label": "求职时间线",
        "description": "找实习/找工作的计划时间",
        "question": "你打算什么时候开始投简历找实习？有具体的目标公司或岗位类型吗？",
    },
    {
        "id": "review_habit",
        "label": "复习习惯",
        "description": "是否有复习计划，如何巩固已学知识",
        "question": "你学过的知识点会定期复习吗？有没有什么复习方法或计划？",
    },
]


# ── 画像状态读写 ────────────────────────────────────

def _load_state() -> dict:
    """读取已有画像状态"""
    if not PROFILE_STATE_FILE.exists():
        return {
            "answered": {},       # {dimension_id: {answer, date}}
            "last_asked": {},     # {dimension_id: date}
            "ask_count": {},      # {dimension_id: count}
            "updated_at": None,
        }
    try:
        return json.loads(PROFILE_STATE_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {
            "answered": {},
            "last_asked": {},
            "ask_count": {},
            "updated_at": None,
        }


def _save_state(state: dict):
    """保存画像状态"""
    from study_trace.storage import atomic_write

    state["updated_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    PROFILE_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(PROFILE_STATE_FILE, json.dumps(state, ensure_ascii=False, indent=2))


def record_answer(dimension_id: str, answer: str):
    """记录用户对某个维度追问的回答"""
    state = _load_state()
    state["answered"][dimension_id] = {
        "answer": answer,
        "date": datetime.datetime.now().strftime("%Y-%m-%d"),
    }
    state["ask_count"][dimension_id] = state["ask_count"].get(dimension_id, 0) + 1
    _save_state(state)


def mark_asked(dimension_id: str):
    """标记已追问过某个维度"""
    state = _load_state()
    state["last_asked"][dimension_id] = datetime.datetime.now().strftime("%Y-%m-%d")
    state["ask_count"][dimension_id] = state["ask_count"].get(dimension_id, 0) + 1
    _save_state(state)


# ── 缺口检测 ────────────────────────────────────────


# ── 画像完整度 ──────────────────────────────────────

def calculate_completeness(records: list | None = None) -> dict:
    """计算画像完整度（参考 LLMuserprofile 的 completeness 指标）

    评估维度：
    - 回答覆盖率：7 个画像维度已回答的比例（权重 50%）
    - 数据丰富度：有足够的学习记录（权重 25%）
    - 字段覆盖率：扩展字段（mastery/material/action/sleep）的使用率（权重 25%）
    """
    state = _load_state()
    answered = state.get("answered", {})

    # 1. 回答覆盖率（50%）
    total_dims = len(PROFILE_DIMENSIONS)
    answered_count = sum(1 for dim in PROFILE_DIMENSIONS if dim["id"] in answered)
    answer_score = answered_count / total_dims if total_dims > 0 else 0

    # 2. 数据丰富度（25%）— 使用去重学习日数，不受重复/空记录影响
    if records:
        study_records = [r for r in records if r.get("type") == "study"]
        unique_study_days = len(set(
            r.get("date") for r in study_records if r.get("date")
        ))
    else:
        unique_study_days = 0

    if unique_study_days >= 10:
        data_score = 1.0
    elif unique_study_days >= 5:
        data_score = 0.6
    elif unique_study_days >= 2:
        data_score = 0.3
    else:
        data_score = 0.0

    # 3. 字段覆盖率（25%）— 仅统计学习记录，排除休息记录
    field_score = 0.0
    if records:
        study_records_for_fields = [r for r in records if r.get("type") == "study"]
        fields_filled = {"mastery": 0, "material_type": 0, "action_type": 0, "sleep_hours": 0}
        for r in study_records_for_fields:
            for f in fields_filled:
                v = r.get(f)
                if v is not None and v != "" and v != 0:
                    fields_filled[f] += 1
        total_checked = max(len(study_records_for_fields), 1) * len(fields_filled)
        total_filled = sum(fields_filled.values())
        field_score = total_filled / total_checked if total_checked > 0 else 0

    # 加权总分
    completeness = answer_score * 50 + data_score * 25 + field_score * 25

    # 各维度详情
    dimension_states = {}
    for dim in PROFILE_DIMENSIONS:
        did = dim["id"]
        if did in answered:
            dimension_states[did] = {
                "label": dim["label"],
                "answered": True,
                "date": answered[did].get("date", ""),
            }
        else:
            dimension_states[did] = {
                "label": dim["label"],
                "answered": False,
                "date": None,
            }

    return {
        "completeness": round(completeness, 1),
        "breakdown": {
            "answer_coverage": {"score": round(answer_score * 50, 1), "weight": 50, "detail": f"{answered_count}/{total_dims} 维度已回答"},
            "data_richness": {"score": round(data_score * 25, 1), "weight": 25, "detail": f"{len(records) if records else 0} 条学习记录"},
            "field_coverage": {"score": round(field_score * 25, 1), "weight": 25, "detail": "扩展字段填充率"},
        },
        "dimensions": dimension_states,
    }


def _record_history(result: dict):
    """将画像完整度快照追加到 profile_history.jsonl（滚动保留最近 52 条）"""
    import json
    import datetime
    history_file = _BASE / "data" / "profile_history.jsonl"
    try:
        history_file.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "date": datetime.date.today().strftime("%Y-%m-%d"),
            "completeness": result["completeness"],
            "breakdown": result["breakdown"],
        }
        with open(history_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        # 滚动：保留最近 52 条
        lines = history_file.read_text(encoding="utf-8").strip().split("\n")
        if len(lines) > 52:
            history_file.write_text("\n".join(lines[-52:]) + "\n", encoding="utf-8")
    except OSError:
        pass  # 历史记录写入失败不影响主流程


def detect_gaps(records: list | None = None) -> list[dict]:
    """分析所有数据源，识别画像缺口

    返回：缺口列表，每个缺口包含 dimension_id, label, question, priority, reason
    """
    state = _load_state()
    gaps = []

    for dim in PROFILE_DIMENSIONS:
        did = dim["id"]

        # 已答过 → 跳过
        if did in state.get("answered", {}):
            continue

        # 最近7天内问过且没回答 → 跳过（避免重复烦扰）
        last_asked = state.get("last_asked", {}).get(did)
        if last_asked:
            try:
                days_since = (datetime.date.today() - datetime.datetime.strptime(last_asked, "%Y-%m-%d").date()).days
                if days_since < 7:
                    continue
            except ValueError:
                pass

        # 问过3次还没答 → 跳过（别追着问了）
        if state.get("ask_count", {}).get(did, 0) >= 3:
            continue

        # 确定优先级和追问内容
        gap = {
            "dimension_id": did,
            "label": dim["label"],
            "description": dim["description"],
            "question": dim["question"],
            "priority": _calc_priority(did, records),
            "reason": _calc_reason(did, records),
        }
        gaps.append(gap)

    # 按优先级排序
    gaps.sort(key=lambda g: g["priority"], reverse=True)
    return gaps


def _calc_priority(dimension_id: str, records: list | None = None) -> int:
    """计算维度优先级（0-10，越高越优先）

    规则：
    - learning_goal: 最高优先级（10），影响所有后续分析方向
    - interview_timeline: 高优先级（9），影响学习节奏
    - weakness_cluster: 如果有卡点记录则为 8，否则 4
    - 其他：默认 5
    """
    base_priorities = {
        "learning_goal": 10,
        "interview_timeline": 9,
        "daily_constraint": 7,
        "learning_style_preference": 6,
        "motivation_pattern": 5,
        "review_habit": 4,
        "weakness_cluster": 4,
    }
    priority = base_priorities.get(dimension_id, 5)

    # weakness_cluster：同一卡点至少出现 2 次才提高优先级（不是任意卡点）
    if dimension_id == "weakness_cluster" and records:
        from collections import Counter
        stuck_counter: Counter[str] = Counter()
        for r in records:
            sp = r.get("stuck_point")
            if sp and sp not in ("无", "无记录", ""):
                stuck_counter[sp] += 1
        if stuck_counter and max(stuck_counter.values()) >= 2:
            priority = 8

    return priority


def _calc_reason(dimension_id: str, records: list | None = None) -> str:
    """给出为什么追问这个维度的理由"""
    reasons = {
        "learning_goal": "我还没完全了解你的具体学习目标和时间规划，这会影响我给建议的方向",
        "interview_timeline": "不知道你计划什么时候找实习，就没法帮你倒推学习节奏",
        "daily_constraint": "不了解你的日常时间安排，给的建议可能不切实际",
        "learning_style_preference": "知道你喜欢什么学习方式，可以推荐更适合你的材料",
        "motivation_pattern": "知道什么情况下你学得进去，可以帮你安排更高效的学习时段",
        "review_habit": "了解复习习惯后，可以帮你规划复习节奏",
        "weakness_cluster": "",
    }
    reason = reasons.get(dimension_id, "")

    # weakness_cluster：有卡点记录时给出具体理由
    if dimension_id == "weakness_cluster" and records:
        stuck_topics = []
        for r in records:
            sp = r.get("stuck_point", "")
            if sp and sp not in ("无", "无记录", ""):
                stuck_topics.append(sp)
        if stuck_topics:
            unique_topics = list(set(stuck_topics))[:3]
            reason = f"你最近在以下问题上卡住过：{'、'.join(unique_topics)}。了解深层原因后可以帮你针对性突破"

    return reason


# ── 输出格式化 ──────────────────────────────────────

def format_gaps(gaps: list[dict], max_count: int = 2, records: list | None = None) -> str:
    """将缺口格式化为可读文本（AI 用于输出追问），顶部显示完整度"""
    completeness_info = calculate_completeness(records) if records else None

    if not gaps:
        if completeness_info:
            pct = completeness_info["completeness"]
            return f"📋 画像完整度: {pct}%\n\n目前没有需要追问的缺口，画像已经比较完整了 🎉"
        return ""

    lines = []
    # 完整度进度条
    if completeness_info:
        pct = completeness_info["completeness"]
        bar_len = 20
        filled = int(pct / 100 * bar_len)
        bar = "█" * filled + "░" * (bar_len - filled)
        lines.append(f"📊 画像完整度: {pct}%  [{bar}]")
        lines.append("")

    lines.append("📋 我想更了解你的一些情况\n")

    for i, gap in enumerate(gaps[:max_count]):
        priority_str = "🔴" if gap["priority"] >= 8 else "🟡"
        lines.append(f"{priority_str} {gap['label']}")
        if gap.get("reason"):
            lines.append(f"   原因：{gap['reason']}")
        lines.append(f"   💬 {gap['question']}")
        if i < len(gaps[:max_count]) - 1:
            lines.append("")

    if len(gaps) > max_count:
        lines.append(f"\n   （还有 {len(gaps) - max_count} 个待了解的问题，以后慢慢聊）")

    lines.append("")
    lines.append("（你也可以直接说'跳过'，我不会反复问）")
    return "\n".join(lines)


# ── CLI 测试入口 ────────────────────────────────────

def main_cli():
    """CLI 入口：查看当前缺口"""
    import sys
    _ENC = dict(encoding="utf-8", errors="replace")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(**_ENC)

    from study_trace.storage import load_all
    records = load_all()
    gaps = detect_gaps(records)
    print(format_gaps(gaps, max_count=5, records=records))


if __name__ == "__main__":
    main_cli()
