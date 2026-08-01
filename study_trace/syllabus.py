"""
study_trace.syllabus - study-assistant 理论事实适配器

功能：
  只读 — 通过专用 HTTP API 读取规范化理论事实，增强分析
  显式写入 — 经 study-assistant Server API 更新理论学习数据

读写统一调用本机 Server API：
  默认 http://127.0.0.1:3001/api
  可用环境变量 STUDY_ASSISTANT_API_URL 覆盖

数据模型（study-trace integration v1）：
  Plan  { id, name, phases[], topics[], answeredExercises, ... }
  Phase { id, name, order }
  Topic { id, title, phaseId, level, parentId, order, detailAvailable, studied,
          timeSpentSeconds, timeLog[], answeredExercises, correctExercises,
          incorrectExercises, weakPoints[], mastery }

使用方式（通过 analyze.py 调用）：
  python -m study_trace.analyze syllabus    # 输出学习计划总览
  python -m study_trace.analyze overview    # 增强版（含进度）
"""

from __future__ import annotations
import json
import math
import os
import sys
import datetime
import re
import urllib.error
import urllib.parse
import urllib.request

# ── 路径配置 ──────────────────────────────────────────

_ASSISTANT_API_URL_ENV = "STUDY_ASSISTANT_API_URL"
_DEFAULT_ASSISTANT_API_URL = "http://127.0.0.1:3001/api"
_ASSISTANT_API_TIMEOUT_SECONDS = 5.0
STUDY_TRACE_THEORY_CONTRACT_VERSION = "study-trace-theory-v1"


class AssistantWriteError(RuntimeError):
    """study-assistant API 不可用或返回无效响应。"""

    def __init__(self, message: str, *, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code

# 测试计划名称模式（自动跳过）
_SKIP_PLAN_NAMES = re.compile(
    r"^(engine-test-plan|reopen-test|pre-test|remove-nonexist|"
    r"empty-topic-plan|empty-graph|empty-topics-test|"
    r"special-chars|dup-edge|time-edge-test)$"
)


def _is_real_plan(plan: dict) -> bool:
    """判断是否为真实学习计划（跳过测试数据）"""
    name = plan.get("name", "")
    if not name:
        return False
    if _SKIP_PLAN_NAMES.match(name):
        return False
    # 至少有 1 个知识点才算有效计划
    return len(plan.get("topics", [])) > 0


# ── 状态诊断 ──────────────────────────────────────────

def check_assistant_status() -> dict:
    """诊断 study-assistant 关联状态

    返回：
    - connected: bool — 是否成功连接
    - api_url: str — 实际使用的 API 根地址
    - plan_count: int — 可读取的计划数
    - error: str | None — 失败原因
    """
    result = {
        "connected": False,
        "api_url": _assistant_api_url(),
        "plan_count": 0,
        "error": None,
    }
    try:
        plans = _plans_from_payload(
            _request_assistant_json("GET", "/study-trace/plans")
        )
        result["connected"] = True
        result["plan_count"] = len(plans)
        if len(plans) == 0:
            result["error"] = "Server 可用但未找到有效学习计划"
    except AssistantWriteError as error:
        result["error"] = str(error)
        result["hint"] = "请先启动 study-assistant Server，或设置 STUDY_ASSISTANT_API_URL。"

    return result


# ── 读取 ──────────────────────────────────────────────

_plans_cache: list[dict] | None = None


def _normalize_topic(topic: dict) -> dict:
    """验证并复制 integration DTO，避免上层依赖原始 Topic JSON。"""
    return {
        "id": str(topic.get("id", "")),
        "title": str(topic.get("title", "")),
        "phaseId": topic.get("phaseId"),
        "level": topic.get("level", 1),
        "parentId": topic.get("parentId"),
        "order": topic.get("order", 0),
        "detailAvailable": topic.get("detailAvailable") is True,
        "studied": topic.get("studied") is True,
        "timeSpentSeconds": topic.get("timeSpentSeconds", 0),
        "answeredExercises": topic.get("answeredExercises", 0),
        "correctExercises": topic.get("correctExercises", 0),
        "incorrectExercises": topic.get("incorrectExercises", 0),
        "weakPoints": list(topic.get("weakPoints", [])),
        "timeLog": list(topic.get("timeLog", [])),
        "mastery": topic.get("mastery"),
    }


def _normalize_plan(plan: dict) -> dict:
    return {
        "id": str(plan.get("id", "")),
        "name": str(plan.get("name", "")),
        "phases": [dict(phase) for phase in plan.get("phases", [])],
        "topics": [_normalize_topic(topic) for topic in plan.get("topics", [])],
        "answeredExercises": plan.get("answeredExercises", 0),
        "correctExercises": plan.get("correctExercises", 0),
        "incorrectExercises": plan.get("incorrectExercises", 0),
    }


def _require_theory_contract(payload: dict) -> None:
    if not isinstance(payload, dict):
        raise AssistantWriteError("study-assistant 返回格式无效：理论 DTO 不是对象")
    if payload.get("contractVersion") != STUDY_TRACE_THEORY_CONTRACT_VERSION:
        raise AssistantWriteError(
            "study-assistant 理论 DTO 合同版本无效："
            f"需要 {STUDY_TRACE_THEORY_CONTRACT_VERSION}"
        )


def _plans_from_payload(payload: dict) -> list[dict]:
    _require_theory_contract(payload)
    plans = payload.get("plans")
    if not isinstance(plans, list):
        raise AssistantWriteError("study-assistant 返回格式无效：缺少 plans")
    return [
        _normalize_plan(plan)
        for plan in plans
        if isinstance(plan, dict) and _is_real_plan(plan)
    ]


def _plan_from_payload(payload: dict) -> dict:
    _require_theory_contract(payload)
    raw = payload.get("plan")
    if not isinstance(raw, dict):
        raise AssistantWriteError("study-assistant 返回格式无效：缺少 plan")
    return _normalize_plan(raw)


def verify_theory_references(catalog: dict, plan: dict | None) -> list[str]:
    """Return catalog topic IDs that are absent from the theory DTO.

    Topic titles are deliberately not considered stable identifiers.
    """
    available_ids = {
        topic.get("id")
        for topic in (plan or {}).get("topics", [])
        if isinstance(topic, dict) and isinstance(topic.get("id"), str)
    }
    missing: list[str] = []
    for task in catalog.get("tasks", []) if isinstance(catalog, dict) else []:
        if not isinstance(task, dict):
            continue
        for reference in task.get("theory", []):
            topic_id = reference.get("topic_id") if isinstance(reference, dict) else None
            if isinstance(topic_id, str) and topic_id not in available_ids and topic_id not in missing:
                missing.append(topic_id)
    return missing


def load_all_plans(use_cache: bool = True) -> list[dict]:
    """通过 integration API 读取所有真实计划。

    use_cache=True 时复用同进程内的缓存（适合单次分析）。
    写入操作后应调用 clear_plans_cache() 刷新。
    """
    global _plans_cache
    if use_cache and _plans_cache is not None:
        return _plans_cache
    try:
        plans = _plans_from_payload(
            _request_assistant_json("GET", "/study-trace/plans")
        )
    except AssistantWriteError:
        return []
    _plans_cache = plans
    return plans


def clear_plans_cache():
    """清除计划缓存（写入操作后调用）"""
    global _plans_cache
    _plans_cache = None


def load_plan(plan_id: str) -> dict | None:
    """通过 integration API 按 ID 加载计划；不可用或不存在时返回 None。"""
    plan, _ = load_plan_with_diagnostic(plan_id)
    return plan


def load_plan_with_diagnostic(plan_id: str) -> tuple[dict | None, str | None]:
    """Load one DTO and retain a diagnostic suitable for execution-card warnings."""
    plan = urllib.parse.quote(plan_id, safe="")
    try:
        payload = _request_assistant_json("GET", f"/study-trace/plans/{plan}")
        return _plan_from_payload(payload), None
    except AssistantWriteError as error:
        return None, str(error)


# ── 统计 ──────────────────────────────────────────────

def get_plan_summary(plan: dict) -> dict:
    """返回单个计划的进度摘要（含分阶段进度和时间统计）"""
    topics = plan.get("topics", [])
    phases = plan.get("phases", [])
    total = len(topics)
    studied = sum(1 for t in topics if t.get("studied"))

    # 分阶段进度
    phase_progress = []
    for phase in sorted(phases, key=lambda p: p.get("order", 0)):
        phase_id = phase["id"]
        phase_topics = [t for t in topics if t.get("phaseId") == phase_id]
        phase_studied = sum(1 for t in phase_topics if t.get("studied"))
        phase_progress.append({
            "phase_id": phase_id,
            "phase_name": phase.get("name", ""),
            "total": len(phase_topics),
            "studied": phase_studied,
            "pct": round(phase_studied / len(phase_topics) * 100, 1) if phase_topics else 0,
        })

    # 时间统计由 integration DTO 提供，不与 study_trace 总计时相加。
    total_seconds = 0
    topic_time_count = 0
    for t in topics:
        ts = t.get("timeSpentSeconds", 0)
        if ts > 0:
            total_seconds += ts
            topic_time_count += 1
    total_hours = round(total_seconds / 3600, 1)

    exercise_total = plan.get("answeredExercises", 0)
    exercise_correct = plan.get("correctExercises", 0)

    return {
        "id": plan["id"],
        "name": plan["name"],
        "total_topics": total,
        "studied_topics": studied,
        "study_progress_pct": round(studied / total * 100, 1) if total > 0 else 0,
        "phase_progress": phase_progress,
        "total_hours": total_hours,
        "topics_with_time": topic_time_count,
        "exercise_total": exercise_total,
        "exercise_correct": exercise_correct,
        "exercise_rate": round(exercise_correct / exercise_total * 100, 1) if exercise_total > 0 else 0,
    }


def get_all_summaries(plans: list[dict] | None = None) -> list[dict]:
    """返回所有计划的进度摘要"""
    if plans is None:
        plans = load_all_plans()
    return [get_plan_summary(p) for p in plans]


# ── 练习统计 ──────────────────────────────────────────

def get_exercise_stats(plans: list[dict] | None = None) -> dict:
    """从 study-assistant 读取所有练习题统计

    聚合 integration API 已计算的知识点级与组卷级答题统计：
    - total: 已作答（有 userAnswer）的练习题数
    - correct: 其中正确的题数
    - rate: 正确率（百分比）
    - plans_contrib: 各计划贡献的题数
    - by_plan: 按计划分组的详细统计

    返回示例：{total: 23, correct: 18, rate: 78.3, plans_contrib: {...}}
    """
    if plans is None:
        plans = load_all_plans()

    total = 0
    correct = 0
    plans_contrib: dict[str, int] = {}
    by_plan: dict[str, dict] = {}

    for plan in plans:
        plan_name = plan.get("name", "未命名")
        plan_answered = plan.get("answeredExercises", 0)
        plan_correct = plan.get("correctExercises", 0)
        total += plan_answered
        correct += plan_correct
        if plan_answered > 0:
            plans_contrib[plan_name] = plan_answered
            by_plan[plan_name] = {
                "total": plan_answered,
                "correct": plan_correct,
                "rate": round(plan_correct / plan_answered * 100, 1),
            }

    rate = round(correct / total * 100, 1) if total > 0 else 0.0
    return {
        "total": total,
        "correct": correct,
        "rate": rate,
        "plans_contrib": plans_contrib,
        "by_plan": by_plan,
    }


# ── 知识点匹配 ──────────────────────────────────────

def _make_keywords(text: str) -> set[str]:
    """从文本中提取关键词（中文二元组 + 英文单词）

    中文使用 2-字符滑动窗口（bigram），按标点/空格分段处理以避免
    在短语边界制造不存在的二元词（例如 "多进程,回射" → 不产生 "程回"）。
    """
    # 英文单词（保持完整）
    english = re.findall(r"[a-zA-Z][a-zA-Z0-9_+#]*", text)
    # 中文二元组：先按非中文字符分段，每段单独生成 bigram
    bigrams = set()
    for segment in re.split(r"[^\u4e00-\u9fff]+", text):
        chinese_chars = re.findall(r"[\u4e00-\u9fff]", segment)
        for i in range(len(chinese_chars) - 1):
            bigrams.add(chinese_chars[i] + chinese_chars[i + 1])
    return set(w.lower() for w in english) | bigrams


def match_topic(content: str, plans: list[dict] | None = None, plan_id: str | None = None) -> dict | None:
    """根据学习内容模糊匹配知识点

    Args:
        content: 学习内容描述文本
        plans: 计划列表，None 则加载全部
        plan_id: 若提供，优先在指定计划中匹配（避免多课程同标题冲突）

    返回：{plan_name, topic_id, topic_title, plan_id} 或 None
    """
    if not content:
        return None
    if plans is None:
        plans = load_all_plans()

    content_kw = _make_keywords(content)
    if not content_kw:
        return None

    # 若提供了 plan_id，优先搜索该计划
    ordered_plans = plans
    if plan_id:
        ordered_plans = [p for p in plans if p["id"] == plan_id] + [p for p in plans if p["id"] != plan_id]

    best_score = 0
    best_match = None

    for plan in ordered_plans:
        for topic in plan.get("topics", []):
            title = topic.get("title", "")
            if not title:
                continue
            title_kw = _make_keywords(title)
            if not title_kw:
                continue
            # 计算重叠度
            overlap = len(content_kw & title_kw)
            # 用 Jaccard 相似度避免短文本匹配偏差
            score = overlap / len(content_kw | title_kw) if (content_kw | title_kw) else 0

            if score > best_score:
                best_score = score
                best_match = {
                    "plan_name": plan.get("name", ""),
                    "plan_id": plan["id"],
                    "topic_id": topic["id"],
                    "topic_title": title,
                    "topic_studied": topic.get("studied", False),
                    "score": round(score, 2),
                }

    # 阈值：分数太低说明没匹配上
    if best_score < 0.15:
        return None
    return best_match


# ── 显式写入（统一通过 study-assistant Server）────────

def _assistant_api_url() -> str:
    configured = os.environ.get(_ASSISTANT_API_URL_ENV, "").strip()
    return (configured or _DEFAULT_ASSISTANT_API_URL).rstrip("/")


def _topic_api_path(plan_id: str, topic_id: str, suffix: str = "") -> str:
    plan = urllib.parse.quote(plan_id, safe="")
    topic = urllib.parse.quote(topic_id, safe="")
    return f"/plans/{plan}/topics/{topic}{suffix}"


def _request_assistant_json(
    method: str, api_path: str, payload: dict | None = None
) -> dict:
    """调用本机 study-assistant API；失败时给出可操作的错误。"""
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        _assistant_api_url() + api_path,
        data=data,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    try:
        with urllib.request.urlopen(
            request, timeout=_ASSISTANT_API_TIMEOUT_SECONDS
        ) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        try:
            detail = error.read().decode("utf-8", errors="replace")
        except OSError:
            detail = ""
        raise AssistantWriteError(
            f"study-assistant 请求失败（HTTP {error.code}）: {detail or error.reason}",
            status_code=error.code,
        ) from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise AssistantWriteError(
            "无法连接 study-assistant Server；请先启动 http://127.0.0.1:3001，"
            f"或设置 {_ASSISTANT_API_URL_ENV}: {error}"
        ) from error

    try:
        decoded = json.loads(raw) if raw else {}
    except json.JSONDecodeError as error:
        raise AssistantWriteError("study-assistant 返回了无效 JSON") from error
    if not isinstance(decoded, dict):
        raise AssistantWriteError("study-assistant 返回格式无效")
    return decoded


def _find_topic(plan_id: str, topic_id: str) -> dict | None:
    plan = load_plan(plan_id)
    if plan is None:
        return None
    return next((topic for topic in plan.get("topics", []) if topic.get("id") == topic_id), None)


def mark_topic_done(plan_id: str, topic_id: str) -> bool:
    """通过 Server 显式标记知识点为已学习（不是已掌握）。"""
    topic = _find_topic(plan_id, topic_id)
    if topic is None or topic.get("studied") is True:
        return False
    try:
        _request_assistant_json(
            "PUT", "/learn" + _topic_api_path(plan_id, topic_id), {"done": True}
        )
    except AssistantWriteError as error:
        if error.status_code == 404:
            return False
        raise
    clear_plans_cache()
    return True


def add_weak_point(plan_id: str, topic_id: str, point: str) -> bool:
    """通过 Server 显式追加薄弱点。"""
    if not isinstance(point, str) or not point.strip():
        return False
    normalized = point.strip()
    topic = _find_topic(plan_id, topic_id)
    if topic is None or normalized in topic.get("weakPoints", []):
        return False
    result = _request_assistant_json(
        "POST",
        "/learn" + _topic_api_path(plan_id, topic_id, "/weak-points"),
        {"point": normalized},
    )
    clear_plans_cache()
    return result.get("changed") is not False


def update_time_spent(plan_id: str, topic_id: str, seconds: int) -> bool:
    """通过 Server 显式累加理论学习时间（秒）。"""
    if (
        isinstance(seconds, bool)
        or not isinstance(seconds, (int, float))
        or not math.isfinite(float(seconds))
        or seconds <= 0
    ):
        return False
    if _find_topic(plan_id, topic_id) is None:
        return False
    try:
        _request_assistant_json(
            "POST", "/learn" + _topic_api_path(plan_id, topic_id, "/time"), {"seconds": seconds}
        )
    except AssistantWriteError as error:
        if error.status_code == 404:
            return False
        raise
    clear_plans_cache()
    return True


# ── 时间日志统计 ──────────────────────────────────────

def get_today_assistant_time(plans: list[dict] | None = None) -> dict:
    """获取今天在 study-assistant 中的学习时间

    扫描所有计划的所有知识点的 timeLog，筛选今天日期的条目。

    返回：
    - seconds: 今天总学习秒数
    - hours: 小时数（保留1位小数）
    - topics: [{plan_name, topic_title, seconds}] 各知识点贡献
    - daily_log: [{date, seconds}] 今天的原始记录
    """
    if plans is None:
        plans = load_all_plans()

    today_str = datetime.date.today().isoformat()
    total_seconds = 0
    topic_list: list[dict] = []

    for plan in plans:
        plan_name = plan.get("name", "")
        for topic in plan.get("topics", []):
            topic_seconds = 0
            for entry in topic.get("timeLog", []):
                if entry.get("date") == today_str:
                    topic_seconds += entry.get("seconds", 0)
            if topic_seconds > 0:
                total_seconds += topic_seconds
                topic_list.append({
                    "plan_name": plan_name,
                    "topic_title": topic.get("title", ""),
                    "seconds": topic_seconds,
                    "minutes": round(topic_seconds / 60, 1),
                })

    topic_list.sort(key=lambda x: -x["seconds"])

    return {
        "seconds": total_seconds,
        "hours": round(total_seconds / 3600, 2),
        "minutes": round(total_seconds / 60, 1),
        "topics": topic_list,
    }


def get_time_log_stats(plans: list[dict] | None = None) -> dict:
    """聚合所有计划的时间日志（timeLog）

    返回：
    - total_seconds: 所有知识点的 timeSpentSeconds 总和
    - total_hours: 总小时数
    - daily: {date: seconds} 按天聚合
    - per_plan: {plan_name: {total_seconds, total_hours}}
    - per_topic: [{plan_name, topic_title, seconds, daily_log}] 前 10 名
    """
    if plans is None:
        plans = load_all_plans()

    total_seconds = 0
    daily: dict[str, int] = {}
    per_plan: dict[str, dict] = {}
    topic_list: list[dict] = []

    for plan in plans:
        plan_name = plan.get("name", "")
        plan_seconds = 0
        for topic in plan.get("topics", []):
            ts = topic.get("timeSpentSeconds", 0)
            total_seconds += ts
            plan_seconds += ts
            # 聚合 timeLog
            daily_log = []
            for entry in topic.get("timeLog", []):
                d = entry.get("date", "")
                s = entry.get("seconds", 0)
                daily[d] = daily.get(d, 0) + s
                daily_log.append({"date": d, "seconds": s})
            if ts > 0:
                topic_list.append({
                    "plan_name": plan_name,
                    "topic_title": topic.get("title", ""),
                    "seconds": ts,
                    "hours": round(ts / 3600, 1),
                    "daily_log": daily_log,
                })
        per_plan[plan_name] = {
            "total_seconds": plan_seconds,
            "total_hours": round(plan_seconds / 3600, 1),
        }

    topic_list.sort(key=lambda x: -x["seconds"])

    return {
        "total_seconds": total_seconds,
        "total_hours": round(total_seconds / 3600, 1),
        "daily": dict(sorted(daily.items())),
        "per_plan": per_plan,
        "top_topics": topic_list[:10],
    }


# ── 输出格式化 ──────────────────────────────────────

def format_syllabus(plans: list[dict] | None = None, matched: dict | None = None, compact: bool = False) -> str:
    """将计划列表格式化为可读文本（含阶段分组和时间统计）

    compact=True 时只展示已学习或已有理论计时的话题，
    无进度的阶段和话题折叠不显示。适用于周报等需要精简的场景。
    """
    if plans is None:
        plans = load_all_plans()

    if not plans:
        return "\n📚 未找到学习计划（study-assistant 数据为空）"

    lines = []
    lines.append("━━━ 学习计划总览 ━━━\n")

    for plan in plans:
        summary = get_plan_summary(plan)
        name = plan.get("name", "未命名计划")
        total = summary["total_topics"]
        studied = summary["studied_topics"]
        pct = summary["study_progress_pct"]
        total_h = summary["total_hours"]

        if studied == total:
            flag = "🎉"
        elif studied > 0:
            flag = "🔥"
        else:
            flag = "⏸️"

        lines.append(f"📚 {name}")
        lines.append(f"   已学习知识点: {studied}/{total} ({pct}%) {flag}")
        if total_h > 0:
            lines.append(f"   累计学习: {total_h}h")

        # 练习统计
        ex_total = summary["exercise_total"]
        ex_correct = summary["exercise_correct"]
        ex_rate = summary["exercise_rate"]
        if ex_total > 0:
            lines.append(f"   练习: {ex_correct}/{ex_total} ({ex_rate}%)")

        # 按阶段输出
        phases = plan.get("phases", [])
        topics = plan.get("topics", [])

        if phases:
            # 有阶段定义：按阶段分组
            sorted_phases = sorted(phases, key=lambda p: p.get("order", 0))
            for phase in sorted_phases:
                phase_id = phase["id"]
                phase_name = phase.get("name", "")
                phase_topics = [t for t in topics if t.get("phaseId") == phase_id]
                if not phase_topics:
                    continue
                phase_studied = sum(1 for t in phase_topics if t.get("studied"))
                phase_pct = round(phase_studied / len(phase_topics) * 100, 1) if phase_topics else 0
                phase_h = sum(t.get("timeSpentSeconds", 0) for t in phase_topics) / 3600
                phase_h_str = f" {phase_h:.1f}h" if phase_h > 0 else ""

                if compact:
                    # compact 模式：只展示有进度的话题
                    active_topics = [t for t in phase_topics if t.get("studied") or t.get("timeSpentSeconds", 0) > 0]
                    if not active_topics:
                        continue  # 本阶段无活跃话题，整段折叠
                    active_studied = sum(1 for t in active_topics if t.get("studied"))
                    active_pct = round(active_studied / len(active_topics) * 100, 1)
                    lines.append(f"\n  ── {phase_name} ({active_studied}/{len(active_topics)} {active_pct}%){phase_h_str} ──")

                    # 根节点
                    root_topics = [t for t in active_topics if t.get("level", 1) == 1]
                    for rt in sorted(root_topics, key=lambda x: x.get("order", 0)):
                        _format_topic_tree(lines, rt, active_topics, matched, indent=2)
                else:
                    lines.append(f"\n  ── {phase_name} ({phase_studied}/{len(phase_topics)} {phase_pct}%){phase_h_str} ──")

                    # 根节点
                    root_topics = [t for t in phase_topics if t.get("level", 1) == 1]
                    for rt in sorted(root_topics, key=lambda x: x.get("order", 0)):
                        _format_topic_tree(lines, rt, topics, matched, indent=2)
        else:
            # 无阶段定义：按 level 分组
            if compact:
                active_topics = [t for t in topics if t.get("studied") or t.get("timeSpentSeconds", 0) > 0]
                if not active_topics:
                    continue
                root_topics = [t for t in active_topics if t.get("level", 1) == 1]
                for rt in sorted(root_topics, key=lambda x: x.get("order", 0)):
                    _format_topic_tree(lines, rt, active_topics, matched, indent=1)
            else:
                root_topics = [t for t in topics if t.get("level", 1) == 1]
                for rt in sorted(root_topics, key=lambda x: x.get("order", 0)):
                    _format_topic_tree(lines, rt, topics, matched, indent=1)

        lines.append("")

    # 匹配状态
    if matched:
        lines.append(f"📍 当前匹配: [{matched['plan_name']}] {matched['topic_title']}")
        if matched["topic_studied"]:
            lines.append("  状态: ✅ 已学习")
        else:
            lines.append("  状态: ⬜ 学习中")
        lines.append("")

    return "\n".join(lines)


def _format_topic_tree(lines: list, node: dict, all_topics: list,
                       matched: dict | None, indent: int):
    """递归格式化知识点树（含时间、薄弱点、前置依赖等信息）"""
    status = "✅" if node.get("studied") else "⬜"
    prefix = "  " * indent
    title = node.get("title", "?")
    marker = " ← 当前" if (matched and node["id"] == matched.get("topic_id")) else ""

    # 时间信息
    ts = node.get("timeSpentSeconds", 0)
    time_str = f" [{ts // 60}min]" if ts >= 60 else f" [{ts}s]" if ts > 0 else ""

    # 薄弱点
    wp = node.get("weakPoints", [])
    wp_str = f" ⚠️{len(wp)}薄弱" if wp else ""

    # 练习
    answered = node.get("answeredExercises", 0)
    correct = node.get("correctExercises", 0)
    ex_str = f" 📝{correct}/{answered}" if answered else ""

    lines.append(f"{prefix}{status} {title}{time_str}{wp_str}{ex_str}{marker}")

    # 查找子节点
    children = [t for t in all_topics if t.get("parentId") == node["id"]]
    for child in sorted(children, key=lambda x: x.get("order", 0)):
        _format_topic_tree(lines, child, all_topics, matched, indent + 1)


# ── CLI ──────────────────────────────────────────────

def main_cli():
    """CLI 入口：python -m study_trace.syllabus"""
    _ENC = dict(encoding="utf-8", errors="replace")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(**_ENC)
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(**_ENC)

    print(format_syllabus())


if __name__ == "__main__":
    main_cli()
