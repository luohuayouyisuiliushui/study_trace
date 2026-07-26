"""
study_trace.syllabus - study-assistant 联动模块

功能：
  只读 — 读取 study-assistant 的学习计划/知识点数据，增强分析
  写入 — 标记完成度、累加学习时间、追加薄弱点

study-assistant 数据位置（自动检测优先级）：
  1. 环境变量 STUDY_ASSISTANT_DIR
  2. 同盘符邻项目 C:\\.a\\study-assistant\\server\\data\\learn\\plans\\
  3. 旧路径 D:/study-assistant/server/data/learn/plans/（向后兼容）

写入统一调用本机 Server API：
  默认 http://127.0.0.1:3001/api/learn
  可用环境变量 STUDY_ASSISTANT_API_URL 覆盖

数据模型（study-assistant v2）：
  Plan  { id, name, phases[], topics[], examPapers[], history[] }
  Phase { id, name, order }
  Topic { id, title, phaseId, level, parentId, order, done, timeSpent,
          timeLog[{date, seconds}], exercises[], weakPoints[],
          prerequisites[], relatedTopics[], difficulty, ... }

使用方式（通过 analyze.py 调用）：
  python -m study_trace.analyze syllabus    # 输出学习计划总览
  python -m study_trace.analyze status      # 增强版（含进度）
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
from pathlib import Path

# ── 路径配置 ──────────────────────────────────────────

_ASSISTANT_API_URL_ENV = "STUDY_ASSISTANT_API_URL"
_DEFAULT_ASSISTANT_API_URL = "http://127.0.0.1:3001/api/learn"
_ASSISTANT_API_TIMEOUT_SECONDS = 5.0


class AssistantWriteError(RuntimeError):
    """study-assistant 写入 API 不可用或返回无效响应。"""

    def __init__(self, message: str, *, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code

# 自动检测候选路径（按优先级排列）
_AUTO_CANDIDATES: list[Path] = []

# 候选 1：邻项目（与 study_trace 同盘符的 study-assistant）
_this_file = Path(__file__).resolve()
for _anchor in [_this_file.parent.parent]:  # study_trace 包根目录 C:\.a\study_trace
    _candidate = _anchor.parent / "study-assistant" / "server" / "data" / "learn" / "plans"
    _AUTO_CANDIDATES.append(_candidate)

# 候选 2：旧路径（向后兼容）
_AUTO_CANDIDATES.append(Path("D:/study-assistant/server/data/learn/plans"))


def resolve_assistant_dir() -> Path | None:
    """解析 study-assistant 计划目录（自动检测 + 环境变量）

    检测逻辑：
    1. 环境变量 STUDY_ASSISTANT_DIR（最高优先级，可设为具体 plans 目录）
    2. 环境变量 STUDY_ASSISTANT_PLANS_DIR（同上，更明确的命名）
    3. 自动检测候选路径（邻项目 > 旧路径）
    4. 如果以上都不存在，返回 None

    返回 None 表示无法找到 study-assistant 数据目录。
    """
    # 环境变量优先（两个可能的变量名）
    for env_var in ("STUDY_ASSISTANT_DIR", "STUDY_ASSISTANT_PLANS_DIR"):
        env_val = os.environ.get(env_var)
        if env_val:
            p = Path(env_val)
            if p.exists():
                return p
            # 如果环境变量指向的是项目根目录而非 plans 子目录，自动补全
            p2 = p / "server" / "data" / "learn" / "plans"
            if p2.exists():
                return p2

    # 自动检测候选路径
    for candidate in _AUTO_CANDIDATES:
        if candidate.exists():
            return candidate

    return None


_resolved_dir: Path | None = None


def _get_plans_dir() -> Path | None:
    """惰性解析 + 缓存 plans 目录路径"""
    global _resolved_dir
    if _resolved_dir is None:
        _resolved_dir = resolve_assistant_dir()
    return _resolved_dir


# 向后兼容：保留 ASSISTANT_PLANS_DIR 变量（测试可注入）
# 实际读取时优先使用 _get_plans_dir()
_resolved = _get_plans_dir()
ASSISTANT_PLANS_DIR = _resolved if _resolved is not None else _AUTO_CANDIDATES[-1]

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
    - plans_dir: str | None — 实际使用的路径
    - plan_count: int — 可读取的计划数
    - error: str | None — 失败原因
    - candidates_checked: list[str] — 检测过的候选路径
    """
    result = {
        "connected": False,
        "plans_dir": None,
        "plan_count": 0,
        "error": None,
        "candidates_checked": [str(c) for c in _AUTO_CANDIDATES],
    }

    # 检查环境变量
    env_val = os.environ.get("STUDY_ASSISTANT_DIR") or os.environ.get("STUDY_ASSISTANT_PLANS_DIR")
    if env_val:
        result["env_override"] = env_val

    # 检查解析到的目录
    plans_dir = ASSISTANT_PLANS_DIR
    result["plans_dir"] = str(plans_dir)

    if not plans_dir.exists():
        # 尝试描述问题
        parent = plans_dir
        while parent != parent.parent:
            if parent.exists():
                result["error"] = f"目录不存在: {plans_dir}，但父目录 {parent} 存在"
                break
            parent = parent.parent
        if result["error"] is None:
            result["error"] = f"目录不存在: {plans_dir}（所有候选路径均无效）"
        result["hint"] = (
            "可通过环境变量 STUDY_ASSISTANT_DIR 或 STUDY_ASSISTANT_PLANS_DIR "
            "指向 study-assistant 的 server/data/learn/plans/ 目录来指定路径。"
        )
        return result

    # 尝试读取计划
    try:
        plans = load_all_plans(use_cache=False)
        result["connected"] = True
        result["plan_count"] = len(plans)
        if len(plans) == 0:
            result["error"] = "目录存在但未找到有效学习计划（可能尚未创建或只有测试数据）"
            result["hint"] = (
                "可通过环境变量 STUDY_ASSISTANT_DIR 或 STUDY_ASSISTANT_PLANS_DIR "
                "指定正确的计划目录。"
            )
    except Exception as e:
        result["error"] = f"读取计划失败: {e}"

    return result


# ── 读取 ──────────────────────────────────────────────

_plans_cache: list[dict] | None = None


def load_all_plans(use_cache: bool = True) -> list[dict]:
    """读取 study-assistant 所有真实计划

    use_cache=True 时复用同进程内的缓存（适合单次分析）。
    写入操作后应调用 clear_plans_cache() 刷新。
    """
    global _plans_cache
    if use_cache and _plans_cache is not None:
        return _plans_cache
    plans_dir = ASSISTANT_PLANS_DIR
    if not plans_dir.exists():
        return []
    plans = []
    for f in sorted(plans_dir.glob("*.json")):
        if f.name.endswith(".bak"):
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            if _is_real_plan(data):
                plans.append(data)
        except (json.JSONDecodeError, OSError):
            continue
    _plans_cache = plans
    return plans


def clear_plans_cache():
    """清除计划缓存（写入操作后调用）"""
    global _plans_cache
    _plans_cache = None


def load_plan(plan_id: str) -> dict | None:
    """按 ID 加载某个计划"""
    f = ASSISTANT_PLANS_DIR / f"{plan_id}.json"
    if not f.exists():
        return None
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


# ── 统计 ──────────────────────────────────────────────

def get_plan_summary(plan: dict) -> dict:
    """返回单个计划的进度摘要（含分阶段进度和时间统计）"""
    topics = plan.get("topics", [])
    phases = plan.get("phases", [])
    total = len(topics)
    done = sum(1 for t in topics if t.get("done"))

    # 分阶段进度
    phase_progress = []
    for phase in sorted(phases, key=lambda p: p.get("order", 0)):
        phase_id = phase["id"]
        phase_topics = [t for t in topics if t.get("phaseId") == phase_id]
        phase_done = sum(1 for t in phase_topics if t.get("done"))
        phase_progress.append({
            "phase_id": phase_id,
            "phase_name": phase.get("name", ""),
            "total": len(phase_topics),
            "done": phase_done,
            "pct": round(phase_done / len(phase_topics) * 100, 1) if phase_topics else 0,
        })

    # 时间统计（从 timeLog 和 timeSpent 聚合）
    total_seconds = 0
    topic_time_count = 0
    for t in topics:
        ts = t.get("timeSpent", 0)
        if ts > 0:
            total_seconds += ts
            topic_time_count += 1
    total_hours = round(total_seconds / 3600, 1)

    # 练习统计
    exercise_total = 0
    exercise_correct = 0
    for t in topics:
        for ex in t.get("exercises", []):
            if ex.get("userAnswer") is not None:
                exercise_total += 1
                if ex.get("correct") is True:
                    exercise_correct += 1
    for paper in plan.get("examPapers", []):
        for result in paper.get("results", []):
            exercise_total += 1
            if result.get("correct") is True:
                exercise_correct += 1

    return {
        "id": plan["id"],
        "name": plan["name"],
        "total_topics": total,
        "done_topics": done,
        "progress_pct": round(done / total * 100, 1) if total > 0 else 0,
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

    遍历所有计划的练习题（知识点级 + 组卷级），统计：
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
        plan_answered = 0
        plan_correct = 0
        for topic in plan.get("topics", []):
            for ex in topic.get("exercises", []):
                if ex.get("userAnswer") is not None:
                    total += 1
                    plan_answered += 1
                    if ex.get("correct") is True:
                        correct += 1
                        plan_correct += 1
        # 组卷（exam papers）里的作答记录
        for paper in plan.get("examPapers", []):
            for result in paper.get("results", []):
                total += 1
                plan_answered += 1
                if result.get("correct") is True:
                    correct += 1
                    plan_correct += 1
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
                    "topic_done": topic.get("done", False),
                    "score": round(score, 2),
                }

    # 阈值：分数太低说明没匹配上
    if best_score < 0.15:
        return None
    return best_match


# ── 写入（统一通过 study-assistant Server）────────────

def _assistant_api_url() -> str:
    configured = os.environ.get(_ASSISTANT_API_URL_ENV, "").strip()
    return (configured or _DEFAULT_ASSISTANT_API_URL).rstrip("/")


def _topic_api_path(plan_id: str, topic_id: str, suffix: str = "") -> str:
    plan = urllib.parse.quote(plan_id, safe="")
    topic = urllib.parse.quote(topic_id, safe="")
    return f"/plans/{plan}/topics/{topic}{suffix}"


def _request_assistant_json(method: str, api_path: str, payload: dict) -> dict:
    """调用本机 study-assistant API；失败时给出可操作的错误。"""
    request = urllib.request.Request(
        _assistant_api_url() + api_path,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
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
            f"study-assistant 写入失败（HTTP {error.code}）: {detail or error.reason}",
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
    """通过 Server 标记知识点为已完成，保留复习状态等写入契约。"""
    topic = _find_topic(plan_id, topic_id)
    if topic is None or topic.get("done") is True:
        return False
    try:
        _request_assistant_json(
            "PUT", _topic_api_path(plan_id, topic_id), {"done": True}
        )
    except AssistantWriteError as error:
        if error.status_code == 404:
            return False
        raise
    clear_plans_cache()
    return True


def add_weak_point(plan_id: str, topic_id: str, point: str) -> bool:
    """通过 Server 追加薄弱点。"""
    if not isinstance(point, str) or not point.strip():
        return False
    normalized = point.strip()
    topic = _find_topic(plan_id, topic_id)
    if topic is None or normalized in topic.get("weakPoints", []):
        return False
    try:
        result = _request_assistant_json(
            "POST",
            _topic_api_path(plan_id, topic_id, "/weak-points"),
            {"point": normalized},
        )
    except AssistantWriteError as error:
        if error.status_code == 404:
            return False
        raise
    clear_plans_cache()
    return result.get("changed") is not False


def update_time_spent(plan_id: str, topic_id: str, seconds: int) -> bool:
    """通过 Server 累加学习时间（秒）。"""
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
            "POST", _topic_api_path(plan_id, topic_id, "/time"), {"seconds": seconds}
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
    - total_seconds: 所有知识点的 timeSpent 总和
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
            ts = topic.get("timeSpent", 0)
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

    compact=True 时只展示有进度（done=True 或 timeSpent > 0）的话题，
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
        done = summary["done_topics"]
        pct = summary["progress_pct"]
        total_h = summary["total_hours"]

        if done == total:
            flag = "🎉"
        elif done > 0:
            flag = "🔥"
        else:
            flag = "⏸️"

        lines.append(f"📚 {name}")
        lines.append(f"   知识点: {done}/{total} ({pct}%) {flag}")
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
                phase_done = sum(1 for t in phase_topics if t.get("done"))
                phase_pct = round(phase_done / len(phase_topics) * 100, 1) if phase_topics else 0
                phase_h = sum(t.get("timeSpent", 0) for t in phase_topics) / 3600
                phase_h_str = f" {phase_h:.1f}h" if phase_h > 0 else ""

                if compact:
                    # compact 模式：只展示有进度的话题
                    active_topics = [t for t in phase_topics if t.get("done") or t.get("timeSpent", 0) > 0]
                    if not active_topics:
                        continue  # 本阶段无活跃话题，整段折叠
                    active_done = sum(1 for t in active_topics if t.get("done"))
                    active_pct = round(active_done / len(active_topics) * 100, 1)
                    lines.append(f"\n  ── {phase_name} ({active_done}/{len(active_topics)} {active_pct}%){phase_h_str} ──")

                    # 根节点
                    root_topics = [t for t in active_topics if t.get("level", 1) == 1]
                    for rt in sorted(root_topics, key=lambda x: x.get("order", 0)):
                        _format_topic_tree(lines, rt, active_topics, matched, indent=2)
                else:
                    lines.append(f"\n  ── {phase_name} ({phase_done}/{len(phase_topics)} {phase_pct}%){phase_h_str} ──")

                    # 根节点
                    root_topics = [t for t in phase_topics if t.get("level", 1) == 1]
                    for rt in sorted(root_topics, key=lambda x: x.get("order", 0)):
                        _format_topic_tree(lines, rt, topics, matched, indent=2)
        else:
            # 无阶段定义：按 level 分组
            if compact:
                active_topics = [t for t in topics if t.get("done") or t.get("timeSpent", 0) > 0]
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
        if matched["topic_done"]:
            lines.append("  状态: ✅ 已完成")
        else:
            lines.append("  状态: ⬜ 学习中")
        lines.append("")

    return "\n".join(lines)


def _format_topic_tree(lines: list, node: dict, all_topics: list,
                       matched: dict | None, indent: int):
    """递归格式化知识点树（含时间、薄弱点、前置依赖等信息）"""
    status = "✅" if node.get("done") else "⬜"
    prefix = "  " * indent
    title = node.get("title", "?")
    marker = " ← 当前" if (matched and node["id"] == matched.get("topic_id")) else ""

    # 时间信息
    ts = node.get("timeSpent", 0)
    time_str = f" [{ts // 60}min]" if ts >= 60 else f" [{ts}s]" if ts > 0 else ""

    # 薄弱点
    wp = node.get("weakPoints", [])
    wp_str = f" ⚠️{len(wp)}薄弱" if wp else ""

    # 练习
    exercises = node.get("exercises", [])
    answered = [e for e in exercises if e.get("userAnswer") is not None]
    correct = sum(1 for e in answered if e.get("correct") is True)
    ex_str = f" 📝{correct}/{len(answered)}" if answered else ""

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
