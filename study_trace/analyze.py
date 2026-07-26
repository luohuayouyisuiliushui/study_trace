"""
study_trace.analyze - AI 可调用的分析接口

用法：
  python -m study_trace.analyze status       # 当前状态快照（含学习计划进度）
  python -m study_trace.analyze weekly       # 本周概况
  python -m study_trace.analyze monthly      # 本月概况
  python -m study_trace.analyze trends       # 趋势分析
  python -m study_trace.analyze summary      # 全量摘要（JSON）
  python -m study_trace.analyze syllabus     # 学习计划总览（study-assistant 联动）
  python -m study_trace.analyze report      # 结构化学习周报（Markdown）
"""

import json
import datetime
import math
import statistics
from pathlib import Path

from study_trace.storage import (
    MAX_BLOCK,
    atomic_write,
    load_all as _load_all,
    _log,
    DATA_DIR as _DATA_DIR,
)

# 与 storage 的数据目录保持一致；STUDY_TRACE_DATA_DIR 子进程因此不会刷新真实摘要。
SUMMARY_FILE: Path = _DATA_DIR / "summary.json"


def set_summary_file(path: Path):
    """注入自定义 summary 文件路径（用于测试隔离）"""
    global SUMMARY_FILE
    SUMMARY_FILE = path


def load_records() -> list:
    return _load_all()


def get_week_boundaries():
    """获取本周一和上周一的日期"""
    today = datetime.date.today()
    monday = today - datetime.timedelta(days=today.weekday())
    last_monday = monday - datetime.timedelta(days=7)
    return last_monday, monday


def get_month_boundaries():
    """获取本月1号和上月1号"""
    today = datetime.date.today()
    first_of_month = today.replace(day=1)
    last_month = first_of_month - datetime.timedelta(days=1)
    first_of_last_month = last_month.replace(day=1)
    return first_of_last_month, first_of_month


def _fmt_date(d):
    return d.strftime("%Y-%m-%d")


def _is_finite_number(value) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
    )


def _is_usable_analysis_record(record) -> bool:
    """Return whether a record can safely participate in read-only analysis."""
    if not isinstance(record, dict) or record.get("type") not in {"study", "rest"}:
        return False

    record_date = record.get("date")
    if not isinstance(record_date, str):
        return False
    try:
        datetime.date.fromisoformat(record_date)
    except ValueError:
        return False

    for field in (
        "weekday", "created_at", "content", "category", "stuck_point",
        "next_start", "status", "plan_id", "task_mode", "support_level",
    ):
        if record.get(field) is not None and not isinstance(record.get(field), str):
            return False

    if record["type"] != "study":
        return True

    duration = record.get("duration_hours")
    if duration is not None and (not _is_finite_number(duration) or duration < 0):
        return False
    sleep_hours = record.get("sleep_hours")
    if sleep_hours is not None and (not _is_finite_number(sleep_hours) or sleep_hours < 0):
        return False

    blocks = record.get("blocks", [])
    if not isinstance(blocks, list) or any(
        isinstance(block, bool)
        or not isinstance(block, int)
        or not 1 <= block <= MAX_BLOCK
        for block in blocks
    ):
        return False

    mastery = record.get("mastery")
    if mastery is not None and (
        isinstance(mastery, bool)
        or not isinstance(mastery, int)
        or not 1 <= mastery <= 5
    ):
        return False

    for field in ("exercise_correct", "exercise_total", "estimate_minutes"):
        value = record.get(field)
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, int) or value < 0
        ):
            return False

    for field in ("material_type", "action_type"):
        tags = record.get(field)
        if tags is not None and not (
            isinstance(tags, str)
            or (isinstance(tags, list) and all(isinstance(tag, str) for tag in tags))
        ):
            return False
    return True


def _usable_analysis_records(records) -> list[dict]:
    """Filter malformed records without modifying the underlying study log."""
    return [record for record in (records or []) if _is_usable_analysis_record(record)]


# ── 查询接口 ──────────────────────────────────────

def records_in_range(records, start_date, end_date):
    """返回日期在 [start, end) 范围内的记录

    日期字符串使用 YYYY-MM-DD 格式，字符串字典序与时间序一致。
    """
    return [
        record
        for record in _usable_analysis_records(records)
        if start_date <= record["date"] < end_date
    ]


def get_estimate_calibration(records=None) -> dict:
    """统计预估用时与实际用时的偏差。

    ``estimate_minutes`` 是任务预估，实际时间继续来自已有的
    ``duration_hours``，不会重复存储 actual_minutes。比例定义为：

    - ``actual_estimate_ratio``：所有可配对记录的实际分钟总和 / 预估分钟总和；
      1.0 表示总体估时基本准确，>1 表示低估。
    - ``median_variance_ratio``：逐条计算 ``(实际-预估)/预估`` 后取中位数；
      保留正负号，方便判断系统性高估或低估。

    没有实际时长的记录仍计入 ``estimated_records``，但不计入配对比例。
    """
    if records is None:
        records = load_records()
    records = _usable_analysis_records(records)

    estimated_records = 0
    paired: list[tuple[float, float]] = []
    for record in records:
        if record.get("type") != "study":
            continue

        estimate = record.get("estimate_minutes")
        if (
            isinstance(estimate, bool)
            or not isinstance(estimate, (int, float))
            or not math.isfinite(float(estimate))
            or estimate <= 0
        ):
            continue
        estimated_records += 1

        actual_hours = record.get("duration_hours")
        if (
            isinstance(actual_hours, bool)
            or not isinstance(actual_hours, (int, float))
            or not math.isfinite(float(actual_hours))
            or actual_hours < 0
        ):
            continue
        paired.append((float(estimate), float(actual_hours) * 60.0))

    result = {
        "estimated_records": estimated_records,
        "paired_records": len(paired),
        "actual_estimate_ratio": None,
        "median_variance_ratio": None,
    }
    if not paired:
        return result

    total_estimate = sum(estimate for estimate, _ in paired)
    total_actual = sum(actual for _, actual in paired)
    variance_ratios = [
        (actual - estimate) / estimate for estimate, actual in paired
    ]
    result.update({
        "estimated_minutes": round(total_estimate, 1),
        "actual_minutes": round(total_actual, 1),
        "actual_estimate_ratio": round(total_actual / total_estimate, 3),
        "median_variance_ratio": round(statistics.median(variance_ratios), 3),
    })
    return result


def summarize_records(records, label="期间"):
    """对一组记录做结构化摘要

    时长计算规则：
    - total_hours：按日期去重后求和（同一天多条记录合并）
    - avg_hours_per_study_day：总时长 / 有时长记录的独特学习天数
    - duration_hours 为 null 或 0 的记录不计入 avg 分母

    新增维度（v1 扩展，可选字段兼容旧数据）：
    - mastery_distribution：自评掌握度分布 1-5
    - material_distribution：学习材料类型分布
    - sleep_avg：平均睡眠时长
    - estimate_calibration：预估分钟与实际小时换算后的校准统计
    """
    records = _usable_analysis_records(records)
    total = len(records)
    study_records = [r for r in records if r.get("type") == "study"]
    rest_days_count = len([r for r in records if r.get("type") == "rest"])

    # 按日期去重计算时长（同一天多条记录合并）
    hours_by_date = {}
    status_count = {}
    stuck_points = []
    categories = {}
    seen_dates_for_study = set()

    # 新增维度聚合
    mastery_values = []
    material_count = {}
    action_count = {}
    sleep_values = []
    task_mode_count = {}
    support_level_count = {}

    for r in study_records:
        date = r.get("date", "")
        dh = r.get("duration_hours")

        # 时长累计（非 null 且 > 0）
        if dh is not None and dh > 0:
            hours_by_date[date] = hours_by_date.get(date, 0) + dh

        # 去重统计独特学习天数
        if date:
            seen_dates_for_study.add(date)

        # 状态分布
        s = r.get("status", "")
        if s:
            status_count[s] = status_count.get(s, 0) + 1

        # 卡住点
        sp = r.get("stuck_point", "")
        if sp and sp not in ("无", "无记录"):
            stuck_points.append(sp)

        # 类别分布（支持多选，以 " | " 或旧格式 " + " 分隔）
        cat_raw = r.get("category", "")
        if cat_raw:
            # 兼容旧数据格式 "理论 + 编码"
            normalized = cat_raw.replace(" + ", " | ")
            for cat in normalized.split(" | "):
                cat = cat.strip()
                if cat and cat != "未选择":
                    categories[cat] = categories.get(cat, 0) + 1

        # ── 新增维度 ────────────────
        # 掌握度
        m = r.get("mastery")
        if m is not None:
            mastery_values.append(m)
        # 材料类型（兼容字符串和数组）
        mt = r.get("material_type")
        if mt:
            items = mt if isinstance(mt, list) else [mt]
            for item in items:
                material_count[item] = material_count.get(item, 0) + 1
        # 学习动作（兼容字符串和数组）
        at = r.get("action_type")
        if at:
            items = at if isinstance(at, list) else [at]
            for item in items:
                action_count[item] = action_count.get(item, 0) + 1
        # 睡眠
        sl = r.get("sleep_hours")
        if sl is not None and sl > 0:
            sleep_values.append(sl)
        # 任务模式
        tm = r.get("task_mode")
        if tm:
            task_mode_count[tm] = task_mode_count.get(tm, 0) + 1
        # 支持层级
        slv = r.get("support_level")
        if slv:
            support_level_count[slv] = support_level_count.get(slv, 0) + 1

    total_hours = sum(hours_by_date.values())
    measured_days = len(hours_by_date)
    unique_study_days = len(seen_dates_for_study)
    avg_hours = round(total_hours / measured_days, 1) if measured_days else 0

    result = {
        "label": label,
        "total_days": total,
        "study_days": len(study_records),
        "unique_study_days": unique_study_days,
        "days_with_recorded_hours": measured_days,
        "rest_days": rest_days_count,
        "total_hours": round(total_hours, 1),
        "avg_hours_per_study_day": avg_hours,
        "status_distribution": dict(sorted(status_count.items())),
        "category_distribution": dict(sorted(categories.items())),
        "stuck_points": stuck_points,
        "estimate_calibration": get_estimate_calibration(study_records),
    }

    # 新增维度（仅在有数据时添加）
    if mastery_values:
        result["mastery_avg"] = round(sum(mastery_values) / len(mastery_values), 1)
        result["mastery_distribution"] = {
            str(k): mastery_values.count(k) for k in sorted(set(mastery_values))
        }
    if material_count:
        result["material_distribution"] = dict(sorted(material_count.items()))
    if action_count:
        result["action_type_distribution"] = dict(sorted(action_count.items()))
    if sleep_values:
        result["sleep_avg"] = round(sum(sleep_values) / len(sleep_values), 1)
    if task_mode_count:
        result["task_mode_distribution"] = dict(sorted(task_mode_count.items()))
    if support_level_count:
        result["support_level_distribution"] = dict(sorted(support_level_count.items()))

    return result


def _record_sort_key(record: dict) -> tuple[str, str]:
    """按日期和创建时间排序，避免同日记录依赖 JSON 文件顺序。"""
    return (
        str(record.get("date", "")),
        str(record.get("created_at", "")),
    )


def get_status(records=None):
    """当前状态快照（含 study-assistant 学习计划进度）"""
    if records is None:
        records = load_records()
    records = _usable_analysis_records(records)
    # 按日期和创建时间降序排列，确保同日多条记录也不依赖文件顺序。
    records = sorted(records, key=_record_sort_key, reverse=True)
    latest = records[0] if records else None
    unique_study_days = {
        r.get("date")
        for r in records
        if r.get("type") == "study" and r.get("date")
    }

    result = {
        # total_records 是可安全参与分析的记录数，不是自然日数。
        "total_records": len(records),
        "unique_study_days": len(unique_study_days),
        "latest": latest,
        "study_streak": _calc_streak(records),
        "estimate_calibration": get_estimate_calibration(records),
        # 时间来源提示：若最新记录的时长来自 study-assistant 预填，分析时需注意不重复累计
        "duration_source": latest.get("duration_source") if latest else None,
    }

    # 尝试匹配 study-assistant 知识点
    if latest and latest.get("content"):
        try:
            from study_trace.syllabus import match_topic, load_all_plans, get_plan_summary
            plans = load_all_plans()
            matched = match_topic(latest["content"], plans)
            if matched:
                result["matched_topic"] = matched
                result["syllabus_summary"] = _get_syllabus_line(plans)
                # 增强：匹配到的计划的详细进度
                for p in plans:
                    if p["id"] == matched["plan_id"]:
                        result["plan_detail"] = get_plan_summary(p)
                        break
        except Exception as e:
            _log(f"syllabus match_topic failed: {e}")

    # 今日 study-assistant 学习时间
    try:
        from study_trace.syllabus import get_today_assistant_time
        today_time = get_today_assistant_time()
        if today_time["seconds"] > 0:
            result["today_assistant_time"] = today_time
    except Exception as e:
        _log(f"get_today_assistant_time failed: {e}")

    # study-assistant 关联状态诊断
    try:
        from study_trace.syllabus import check_assistant_status
        result["assistant_status"] = check_assistant_status()
    except Exception as e:
        _log(f"check_assistant_status failed: {e}")

    # STATUS.md 今日计划 vs 实际对比
    try:
        from study_trace.status_md import compare_plan_vs_actual, get_today_entry
        comparison = compare_plan_vs_actual()
        if comparison.get("plan") or comparison.get("actual"):
            result["status_md"] = comparison
        today_entry = get_today_entry()
        if today_entry and today_entry.get("must"):
            result["status_md_today_must"] = today_entry.get("must")
    except Exception as e:
        _log(f"status_md integration failed: {e}")

    # 学习计划 v7 进度
    try:
        from study_trace.plan_progress import get_plan_progress
        plan_progress = get_plan_progress()
        if plan_progress:
            result["plan_progress"] = plan_progress
    except Exception as e:
        _log(f"plan_progress integration failed: {e}")

    return result


def _get_syllabus_line(plans=None) -> str:
    """返回学习计划进度一行摘要"""
    if plans is None:
        try:
            from study_trace.syllabus import load_all_plans
            plans = load_all_plans()
        except Exception as e:
            _log(f"load_all_plans failed: {e}")
            return ""
    if not plans:
        return ""
    parts = []
    for p in plans:
        n = p.get("name", "")
        total = len(p.get("topics", []))
        done = sum(1 for t in p["topics"] if t.get("done"))
        pct = round(done / total * 100, 1) if total else 0
        parts.append(f"{n}: {done}/{total} ({pct}%)")
    return " | ".join(parts)


def _calc_streak(records):
    """计算连续学习天数（从最近的学习日往回数）

    规则：
    - 同一天的重复记录会跳过，不打断连续
    - 休息日（type=rest）被跳过；因休息日在日期上造成断档，后续学习日不连续 → 连续被打断
    例如：[7/5 study, 7/4 rest, 7/3 study] → streak=1（7/4的休息造成日期间隔2天，连续中断）
    - 记录会被自动按日期降序排列（新→旧），不依赖调用者排序
    """
    records = _usable_analysis_records(records)
    # 按日期降序排列，确保从最新到最旧遍历
    records = sorted(records, key=lambda r: r.get("date", ""), reverse=True)
    prev_date = None
    streak = 0
    for r in records:
        try:
            date_str = r.get("date", "")
            if not date_str:
                continue
            d = datetime.datetime.strptime(date_str, "%Y-%m-%d").date()
            if r.get("type") != "study":
                continue
            if prev_date is None:
                prev_date = d
                streak = 1
            elif d == prev_date:
                continue  # 同一天多条记录 → 跳过，不打断
            elif (prev_date - d).days == 1:
                prev_date = d
                streak += 1
            else:
                break
        except Exception:
            continue  # 单条记录解析失败不应打断连续计算
    return streak
def get_weekly(records=None):
    """本周概况"""
    if records is None:
        records = load_records()
    last_monday, monday = get_week_boundaries()
    today = datetime.date.today()
    # 上限为今天+1（与 monthly 行为一致，避免把未来日期算入本周）
    week_end_raw = monday + datetime.timedelta(days=7)
    week_end = min(week_end_raw, today + datetime.timedelta(days=1))
    this_week = records_in_range(records, _fmt_date(monday), _fmt_date(week_end))
    last_week = records_in_range(records, _fmt_date(last_monday), _fmt_date(monday))
    return {
        "this_week": summarize_records(this_week, "本周"),
        "last_week": summarize_records(last_week, "上周"),
    }


def get_monthly(records=None):
    """本月概况"""
    if records is None:
        records = load_records()
    first_last, first_this = get_month_boundaries()
    today = datetime.date.today()
    # 上限为今天+1（确保今天数据被包含），且不超过下个月1号
    end_candidate = today + datetime.timedelta(days=1)
    next_month = first_this.replace(day=28) + datetime.timedelta(days=4)
    next_month_first = next_month.replace(day=1)
    end_date = min(end_candidate, next_month_first)
    this_month = records_in_range(records, _fmt_date(first_this), _fmt_date(end_date))
    last_month = records_in_range(records, _fmt_date(first_last), _fmt_date(first_this))
    return {
        "this_month": summarize_records(this_month, "本月"),
        "last_month": summarize_records(last_month, "上月"),
    }


def get_trends(records=None):
    """趋势分析：过去4周对比"""
    if records is None:
        records = load_records()
    today = datetime.date.today()
    week_labels = ["上周", "上两周", "上三周", "上四周"]
    weeks = []
    for i in range(4):
        end = today - datetime.timedelta(days=today.weekday() + 7 * i)
        start = end - datetime.timedelta(days=7)
        week_records = records_in_range(records, _fmt_date(start), _fmt_date(end))
        weeks.append(summarize_records(week_records, week_labels[i]))
    return {"weekly_trend": weeks}


def build_summary():
    """生成全量摘要并写入 summary.json（原子写入）

    注意：all_records 仅保留最近 30 天，避免 AI context 膨胀。
    """
    all_records = _usable_analysis_records(load_records())
    thirty_days_ago = (datetime.date.today() - datetime.timedelta(days=30)).strftime("%Y-%m-%d")
    recent_records = [r for r in all_records if r["date"] >= thirty_days_ago]

    summary = {
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "status": get_status(all_records),
        "weekly": get_weekly(all_records),
        "monthly": get_monthly(all_records),
        "trends": get_trends(all_records),
        "estimate_calibration": get_estimate_calibration(all_records),
        "all_records": recent_records,
    }
    # today_assistant_time 已包含在 status 中，同步到顶层方便读取
    status_data = summary["status"]
    if "today_assistant_time" in status_data:
        summary["today_assistant_time"] = status_data["today_assistant_time"]
    SUMMARY_FILE.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(SUMMARY_FILE, json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


# ── syllabus（study-assistant 联动）──────────────────

def get_syllabus(plans=None):
    """获取学习计划总览（含阶段进度、时间统计、练习统计）"""
    try:
        from study_trace.syllabus import (
            format_syllabus, load_all_plans, get_plan_summary,
            get_exercise_stats, get_time_log_stats,
        )
        if plans is None:
            plans = load_all_plans()
        summaries = [get_plan_summary(p) for p in (plans or [])]
        exercise = get_exercise_stats(plans)
        time_stats = get_time_log_stats(plans)
        return {
            "syllabus_text": format_syllabus(plans),
            "summaries": summaries,
            "exercise_stats": exercise,
            "time_stats": {
                "total_hours": time_stats["total_hours"],
                "per_plan": time_stats["per_plan"],
            },
        }
    except Exception as e:
        return {"syllabus_text": f"\n❌ 读取学习计划失败: {e}", "summaries": []}


# ── 辅助函数 ────────────────────────────────────────

def _ascii_bar(value: int, max_val: int, width: int = 20) -> str:
    """生成 ASCII 进度条"""
    filled = round(value / max_val * width) if max_val > 0 else 0
    return "█" * filled + "░" * (width - filled)


def _ascii_bar_chart(items: list[tuple[str, int]], title: str = "",
                     sort_by_value: bool = True) -> str:
    """生成 ASCII 柱状图

    items: [(label, value), ...]
    """
    if not items:
        return ""
    if sort_by_value:
        items = sorted(items, key=lambda x: -x[1])
    max_val = max(v for _, v in items)
    lines = []
    if title:
        lines.append(f"**{title}**")
        lines.append("")
    for label, val in items:
        bar = _ascii_bar(val, max_val)
        lines.append(f"  {label}: {bar} {val}")
    return "\n".join(lines)


def get_detailed_analysis(records: list) -> dict:
    """增强统计分析：日效率、块效率、学习趋势

    对应文档"阶段三：增强分析 — 加入统计分析"的要求。
    """
    records = _usable_analysis_records(records)
    if not records:
        return {}

    study_records = [r for r in records if r.get("type") == "study"]

    # 1. 星期效率分析：哪天学习状态最好
    weekday_status = {}  # {weekday_name: {status: count, total: count}}
    weekday_order = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    for r in study_records:
        wd = r.get("weekday", "")
        st = r.get("status", "")
        if wd and st:
            if wd not in weekday_status:
                weekday_status[wd] = {"total": 0, "status_count": {}}
            weekday_status[wd]["total"] += 1
            weekday_status[wd]["status_count"][st] = \
                weekday_status[wd]["status_count"].get(st, 0) + 1

    # 2. 块效率分析：哪块学习产出最好
    #    统计每块的平均掌握度
    block_mastery = {}  # {block_num: [mastery_values]}
    block_hours = {}
    for r in study_records:
        for b in r.get("blocks", []):
            block_hours.setdefault(b, 0)
            block_hours[b] += r.get("duration_hours") or 0
            m = r.get("mastery")
            if m is not None:
                block_mastery.setdefault(b, []).append(m)

    # 3. 学习趋势：最近 7 天每日时长
    today = datetime.date.today()
    daily_hours = []
    for i in range(6, -1, -1):
        day = today - datetime.timedelta(days=i)
        day_str = day.strftime("%Y-%m-%d")
        day_hours = 0.0
        for r in study_records:
            if r.get("date") == day_str:
                day_hours += r.get("duration_hours") or 0
        daily_hours.append((day_str[-5:], round(day_hours, 1)))  # "07-06" 格式

    # 4. 状态与掌握度相关性
    status_mastery = {}
    for r in study_records:
        st = r.get("status", "")
        m = r.get("mastery")
        if st and m is not None:
            status_mastery.setdefault(st, []).append(m)

    # 5. 块使用热力图（ASCII）
    block_names = {
        1: "①07:15", 2: "②09:00", 3: "③10:45", 4: "④14:10",
        5: "⑤19:00", 6: "⑥20:40", 7: "⑦22:20",
    }
    block_heat = []
    for b in sorted(set(block_names) | set(block_hours)):
        count = block_hours.get(b, 0)
        label = block_names.get(b, f"块{b}")
        block_heat.append((label, round(count, 1)))

    # 6. 学习风格分析（碎片化 vs 集中式）
    #    平均每日块数 + 平均单次时长
    days_with_records = set(r.get("date") for r in study_records if r.get("date"))
    total_blocks = sum(len(r.get("blocks", [])) for r in study_records if r.get("date"))
    avg_blocks_per_day = round(total_blocks / len(days_with_records), 1) if days_with_records else 0
    # 有 duration 的记录的平均时长
    durations = [r.get("duration_hours") for r in study_records if r.get("duration_hours")]
    avg_session_hours = round(sum(durations) / len(durations), 1) if durations else 0

    if avg_blocks_per_day >= 3 or avg_session_hours >= 3:
        learning_style = "集中式（长时间深入学习）"
    elif avg_blocks_per_day <= 1.5 and avg_session_hours <= 1.5:
        learning_style = "碎片化（短时间多次学习）"
    else:
        learning_style = "混合式"
    learning_style_detail = f"平均每日 {avg_blocks_per_day} 个学习块，单次平均 {avg_session_hours}h"

    # 7. 复习规律分析
    review_records = [r for r in study_records if "复习" in (r.get("category") or "")]
    theory_records = [r for r in study_records if "理论" in (r.get("category") or "")]
    review_ratio = round(len(review_records) / max(len(theory_records), 1) * 100, 1) if theory_records else 0
    review_gap = ""
    if review_records and theory_records:
        # 找最近的理论→复习间隔
        theory_dates = sorted(set(r["date"] for r in theory_records))
        review_dates = sorted(set(r["date"] for r in review_records))
        if theory_dates and review_dates:
            first_review = review_dates[0]
            nearby_theory = [d for d in theory_dates if d <= first_review]
            if nearby_theory:
                gap_days = (datetime.datetime.strptime(first_review, "%Y-%m-%d") -
                           datetime.datetime.strptime(nearby_theory[-1], "%Y-%m-%d")).days
                review_gap = f"学后约 {gap_days} 天复习"
    # 练习正确率
    exercise_acc = None
    total_correct = sum(r.get("exercise_correct") or 0 for r in study_records)
    total_exercises = sum(r.get("exercise_total") or 0 for r in study_records)
    if total_exercises > 0:
        exercise_acc = round(total_correct / total_exercises * 100, 1)

    return {
        "weekday_analysis": weekday_status,
        "weekday_order": weekday_order,
        "daily_trend": daily_hours,
        "status_mastery": status_mastery,
        "block_heat": block_heat,
        "learning_style": learning_style,
        "learning_style_detail": learning_style_detail,
        "review_ratio": review_ratio,
        "review_gap": review_gap,
        "exercise_accuracy": exercise_acc,
        "estimate_calibration": get_estimate_calibration(study_records),
    }


# ── STATUS.md 报告辅助函数 ─────────────────────────

def _build_status_md_section(records) -> str:
    """构建周报中的 STATUS.md 每日执行日志部分。

    读取 STATUS.md，展示最近 7 天的 Must vs Done 对比。
    """
    try:
        from study_trace.status_md import (
            parse_status_md,
            get_status_path,
            _get_must_status_for_date,
        )
        from datetime import date, timedelta

        status_path = get_status_path()
        if status_path is None:
            return ""
        entries = parse_status_md(status_path)
        if not entries:
            return ""

        today = date.today()
        lines = ["## STATUS.md 每日执行日志", ""]

        has_content = False
        for i in range(7):
            day = today - timedelta(days=i)
            day_str = day.strftime("%Y-%m-%d")
            entry = entries.get(day_str)
            if not entry:
                continue

            must = entry.get("must", "").strip()
            done = entry.get("done", "").strip()
            blocked = entry.get("blocked", "").strip()
            must_status = _get_must_status_for_date(day_str, records)

            if not must and not done:
                continue

            has_content = True
            weekday_cn = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][day.weekday()]
            lines.append(f"### {day_str} {weekday_cn}")
            lines.append("")

            if must:
                # 判断 Must 完成状态
                if must_status == "done":
                    status_icon = "✅"
                elif must_status == "partial":
                    status_icon = "🟡"
                elif must_status == "blocked":
                    status_icon = "🚫"
                elif must_status == "deferred":
                    status_icon = "⏸️"
                else:
                    status_icon = "❔"
                # 截断过长文本
                must_short = must[:80] + "..." if len(must) > 80 else must
                status_suffix = f"（{must_status}）" if must_status else "（未显式记录结果）"
                lines.append(f"- {status_icon} **Must**: {must_short} {status_suffix}")

            if done:
                done_short = done[:80] + "..." if len(done) > 80 else done
                lines.append(f"- **Done**: {done_short}")

            if blocked and blocked not in ("无", ""):
                lines.append(f"- ⚠️ **Blocked**: {blocked}")

            # 明日规划（从下一天条目读取 Must）
            next_day = day + timedelta(days=1)
            next_entry = entries.get(next_day.strftime("%Y-%m-%d"))
            if next_entry and next_entry.get("must"):
                next_must = next_entry["must"][:80] + "..." if len(next_entry["must"]) > 80 else next_entry["must"]
                lines.append(f"- 📅 **明日 Must**: {next_must}")

            lines.append("")

        if has_content:
            return "\n".join(lines)
        return ""
    except Exception as e:
        _log(f"STATUS.md report section failed: {e}")
        return ""


# ── report（结构化报告生成，参考 DataAgent 报告设计）───

def get_report(records=None):
    """生成结构化学习报告（Markdown 格式）

    参考 DataAgent 的智能报告生成 + InsightFlow-AI 的多维分析。
    输出包含：概览、时段分析、学习内容、卡点追踪、画像完整度、建议。
    """
    if records is None:
        records = load_records()
    records = _usable_analysis_records(records)
    today = datetime.date.today()

    # 过去 7 天（含今天），确保学习天数统计有稳定窗口
    seven_days_ago = today - datetime.timedelta(days=6)
    week_records = records_in_range(
        records, _fmt_date(seven_days_ago), _fmt_date(today + datetime.timedelta(days=1))
    )
    # Tags absent from historic conversational records are inferred only in
    # this report view.  The underlying study log remains unchanged.
    from study_trace.tagging import resolve_learning_tags, with_inferred_learning_tags

    report_week_records = [
        with_inferred_learning_tags(record) for record in week_records
    ]
    weekly = summarize_records(report_week_records, "最近7天")

    # 最新记录按日期和创建时间排序，不依赖 JSON 文件顺序。
    latest = max(records, key=_record_sort_key) if records else None
    latest_tags = resolve_learning_tags(latest) if latest else None

    # 时段分析（块使用频率 — 本周）
    block_usage = {}
    for r in week_records:
        for b in r.get("blocks", []):
            block_usage[b] = block_usage.get(b, 0) + 1

    # 块时间映射
    from study_trace.storage import BLOCK_NAMES

    # 连续学习
    streak = _calc_streak(records)

    # 卡点聚合（限定本周，避免历史问题误认为本周问题）
    all_stuck = {}
    for r in week_records:
        sp = r.get("stuck_point", "")
        if sp and sp not in ("无", "无记录", ""):
            all_stuck[sp] = all_stuck.get(sp, 0) + 1

    # 画像完整度
    completeness_str = ""
    try:
        from study_trace.profile import calculate_completeness
        ci = calculate_completeness(records)
        pct = ci["completeness"]
        bar_len = 20
        filled = int(pct / 100 * bar_len)
        bar = "█" * filled + "░" * (bar_len - filled)
        completeness_str = f"📊 **画像完整度**: {pct}%  [{bar}]"
    except Exception as e:
        _log(f"calculate_completeness failed: {e}")

    # 学习计划进度
    syllabus_str = ""
    exercise_str = ""
    time_str = ""
    try:
        from study_trace.syllabus import (
            format_syllabus, load_all_plans, match_topic,
            get_exercise_stats, get_time_log_stats,
        )
        plans = load_all_plans()
        if plans:
            syllabus_str = format_syllabus(plans, matched=None, compact=True)
            # 练习统计
            ex = get_exercise_stats(plans)
            if ex["total"] > 0:
                ex_mark = "✅" if ex["rate"] >= 80 else "🟡" if ex["rate"] >= 60 else "🔴"
                exercise_str = f"- **study-assistant 练习正确率**: {ex['correct']}/{ex['total']} ({ex['rate']}%) {ex_mark}"
                if ex.get("by_plan"):
                    for pn, pd in ex["by_plan"].items():
                        exercise_str += f"\n  - {pn}: {pd['correct']}/{pd['total']} ({pd['rate']}%)"
            # 时间统计
            ts = get_time_log_stats(plans)
            if ts["total_hours"] > 0:
                time_str = f"- **study-assistant 累计学习时间**: {ts['total_hours']}h"
                if ts.get("per_plan"):
                    for pn, pd in ts["per_plan"].items():
                        if pd["total_hours"] > 0:
                            time_str += f"\n  - {pn}: {pd['total_hours']}h"
    except Exception as e:
        _log(f"syllabus stats failed: {e}")

    # ── 组装报告 ──
    lines = []
    week_label = f"{seven_days_ago.month}/{seven_days_ago.day}-{today.month}/{today.day}"

    lines.append(f"# 📊 学习周报 — {week_label}")
    lines.append(f"> 生成时间: {today.isoformat()} · 统计范围: 过去 7 天")
    lines.append("")

    # 1. 概览
    lines.append("## 概览")
    lines.append("")
    lines.append(f"- **学习天数**: {weekly.get('unique_study_days', 0)} 天")
    lines.append(f"- **总时长**: {weekly.get('total_hours', 0)}h")
    lines.append(f"- **日均**: {weekly.get('avg_hours_per_study_day', 0)}h")
    lines.append(f"- **连续学习**: {streak} 天 {'🔥' if streak >= 3 else ''}")
    lines.append(f"- **总记录数**: {len(records)} 条")
    lines.append("")

    # 状态分布
    status_dist = weekly.get("status_distribution", {})
    if status_dist:
        status_line = " | ".join(f"{k}: {v}次" for k, v in status_dist.items())
        lines.append(f"- **状态分布**: {status_line}")

    task_mode_dist = weekly.get("task_mode_distribution", {})
    if task_mode_dist:
        task_mode_line = " | ".join(f"{k}: {v}次" for k, v in task_mode_dist.items())
        lines.append(f"- **任务模式分布**: {task_mode_line}")

    support_level_dist = weekly.get("support_level_distribution", {})
    if support_level_dist:
        support_level_line = " | ".join(
            f"{k}: {v}次" for k, v in support_level_dist.items()
        )
        lines.append(f"- **支持层级分布**: {support_level_line}")

    # 掌握度
    mastery_avg = weekly.get("mastery_avg")
    if mastery_avg is not None:
        stars = "★" * round(mastery_avg) + "☆" * (5 - round(mastery_avg))
        lines.append(f"- **平均掌握度**: {mastery_avg}/5  {stars}")

    # 睡眠
    sleep_avg = weekly.get("sleep_avg")
    if sleep_avg is not None:
        flag = "✅" if sleep_avg >= 7 else "⚠️"
        lines.append(f"- **平均睡眠**: {sleep_avg}h {flag}")
    lines.append("")

    # 2. 时段分析
    lines.append("## 时段分析")
    lines.append("")
    if block_usage:
        sorted_blocks = sorted(block_usage.items(), key=lambda x: -x[1])
        for b, count in sorted_blocks:
            name = BLOCK_NAMES.get(b, f"块{b}")
            bar = "█" * count
            lines.append(f"- {name}: {bar} {count}次")
    else:
        lines.append("暂无时段数据")
    lines.append("")

    # 3. 学习内容
    if latest and latest.get("content"):
        lines.append("## 学习内容")
        lines.append("")
        lines.append(f"**最新**: {latest['content']}")
        category_label = latest_tags.category or "未分类"
        if "category" in latest_tags.inferred_fields:
            category_label += "（推断）"
        lines.append(f"**类别**: {category_label}")
        lines.append(f"**状态**: {latest.get('status', '')}")
        if latest.get("mastery"):
            lines.append(f"**掌握度**: {latest['mastery']}/5")
        if latest_tags.material_type:
            material_label = " | ".join(latest_tags.material_type)
            if "material_type" in latest_tags.inferred_fields:
                material_label += "（推断）"
            lines.append(f"**学习材料**: {material_label}")
        if latest_tags.action_type:
            action_label = " | ".join(latest_tags.action_type)
            if "action_type" in latest_tags.inferred_fields:
                action_label += "（推断）"
            lines.append(f"**学习动作**: {action_label}")
        if latest.get("task_mode"):
            lines.append(f"**任务模式**: {latest['task_mode']}")
        if latest.get("support_level"):
            lines.append(f"**支持层级**: {latest['support_level']}")
        if latest.get("next_start"):
            lines.append(f"**明天起点**: {latest['next_start']}")
        lines.append("")

    # 4. 学习计划进度
    if syllabus_str:
        lines.append("## 学习计划(study-assistant)进度")
        lines.append("")
        lines.append(syllabus_str)
        lines.append("")

    # 4a. 学习计划 v7 进度
    try:
        from study_trace.plan_progress import get_report_section
        plan_v7_section = get_report_section()
        if plan_v7_section:
            lines.append(plan_v7_section)
            lines.append("")
    except Exception as e:
        _log(f"plan_v7 report section failed: {e}")

    # 4b. 练习与时间统计（来自 study-assistant）
    if exercise_str or time_str:
        lines.append("## study-assistant 统计")
        lines.append("")
        if time_str:
            lines.append(time_str)
        if exercise_str:
            lines.append(exercise_str)
        lines.append("")

    # 4c. STATUS.md 每日执行日志（带异常保护，失败不影响报告主体）
    try:
        status_md_section = _build_status_md_section(records)
        if status_md_section:
            lines.append(status_md_section)
            lines.append("")
    except Exception as e:
        from study_trace.storage import _log
        _log(f"STATUS.md 章节生成失败: {e}")
        lines.append("⚠ STATUS.md 章节（读取失败，已跳过）")
        lines.append("")

    # 5. 卡点追踪
    if all_stuck:
        lines.append("## 卡点追踪")
        lines.append("")
        for sp, count in sorted(all_stuck.items(), key=lambda x: -x[1]):
            label = "🔴" if count >= 2 else "🟡"
            lines.append(f"- {label} **{sp}** (出现 {count} 次)")
        lines.append("")
    else:
        lines.append("## 卡点追踪")
        lines.append("")
        lines.append("✅ 暂无待处理的卡点")
        lines.append("")

    # 6. 画像完整度
    if completeness_str:
        lines.append("## 画像完整度")
        lines.append("")
        lines.append(completeness_str)
        lines.append("")

    # 7. 标签分布
    inferred_tag_fields = {
        field
        for record in week_records
        for field in resolve_learning_tags(record).inferred_fields
    }
    inferred_suffix = "（含内容推断）" if inferred_tag_fields else ""
    cat_dist = weekly.get("category_distribution", {})
    if cat_dist:
        lines.append(f"## 学习分类分布{inferred_suffix}")
        lines.append("")
        for cat, count in sorted(cat_dist.items(), key=lambda x: -x[1]):
            bar = "█" * count
            lines.append(f"- {cat}: {bar} {count}次")
        lines.append("")

    for title, distribution in (
        ("学习材料分布", weekly.get("material_distribution", {})),
        ("学习动作分布", weekly.get("action_type_distribution", {})),
    ):
        if distribution:
            lines.append(f"## {title}{inferred_suffix}")
            lines.append("")
            for tag, count in sorted(distribution.items(), key=lambda x: -x[1]):
                bar = "█" * count
                lines.append(f"- {tag}: {bar} {count}次")
            lines.append("")

    # 8. 各课程统计（多课程隔离）
    plan_records = {}
    for r in records:
        pid = r.get("plan_id")
        if pid:
            plan_records.setdefault(pid, []).append(r)
    if plan_records:
        lines.append("## 各课程学习统计")
        lines.append("")
        try:
            from study_trace.syllabus import load_all_plans, get_plan_summary
            all_plans = load_all_plans()
            plan_map = {p["id"]: p for p in all_plans}
            for pid, precords in sorted(plan_records.items()):
                plan = plan_map.get(pid)
                name = plan["name"] if plan else f"未知课程({pid[:8]}...)"
                total_h = sum(r.get("duration_hours") or 0 for r in precords)
                count = len(precords)
                lines.append(f"- **{name}**: {count} 条记录, {total_h}h")
                # 使用增强的 get_plan_summary
                if plan:
                    ps = get_plan_summary(plan)
                    lines.append(f"  - 知识点进度: {ps['done_topics']}/{ps['total_topics']} ({ps['progress_pct']}%)")
                    if ps["total_hours"] > 0:
                        lines.append(f"  - 累计学习时间: {ps['total_hours']}h")
                    if ps["exercise_total"] > 0:
                        lines.append(f"  - 练习正确率: {ps['exercise_correct']}/{ps['exercise_total']} ({ps['exercise_rate']}%)")
                    # 阶段进度
                    for pp in ps.get("phase_progress", []):
                        if pp["total"] > 0:
                            lines.append(f"    - {pp['phase_name']}: {pp['done']}/{pp['total']} ({pp['pct']}%)")
            lines.append("")
        except Exception as e:
            _log(f"per-course stats failed: {e}")

    # 9. 增强分析：星期效率 + 学习趋势图
    try:
        da = get_detailed_analysis(records)
        if da:
            # 学习趋势图
            trend = da.get("daily_trend", [])
            if trend:
                lines.append("## 学习趋势")
                lines.append("")
                lines.append("最近 7 天每日学习时长：")
                lines.append("")
                max_h = max(v for _, v in trend) if trend else 1
                for day_label, hours in trend:
                    bar = _ascii_bar(int(hours * 10), int(max_h * 10))
                    lines.append(f"  {day_label}: {bar} {hours}h")
                lines.append("")

            # 星期效率分析
            wd_data = da.get("weekday_analysis", {})
            wd_order = da.get("weekday_order", [])
            if wd_data:
                lines.append("## 星期效率分析")
                lines.append("")
                lines.append("哪几天学习状态最好：")
                lines.append("")
                for wd in wd_order:
                    if wd in wd_data:
                        info = wd_data[wd]
                        sc = info.get("status_count", {})
                        best = max(sc, key=sc.get) if sc else "无"
                        status_line = " | ".join(f"{k}:{v}" for k, v in sorted(sc.items()))
                        lines.append(f"  - **{wd}** ({info['total']}次): {status_line}")
                lines.append("")

            # 块使用热力图
            bh = da.get("block_heat", [])
            if bh:
                lines.append("## 块效率排行")
                lines.append("")
                sorted_bh = sorted(bh, key=lambda x: -x[1])
                lines.append(_ascii_bar_chart(sorted_bh, "各学习块累计时长"))
                lines.append("")

            # 学习风格分析（碎片化 vs 集中式）
            ls = da.get("learning_style")
            if ls:
                lines.append("## 学习风格分析")
                lines.append("")
                lines.append(f"- **风格**: {ls}")
                lines.append(f"- **细节**: {da.get('learning_style_detail', '')}")
                lines.append("")

            # 复习规律分析
            rr = da.get("review_ratio")
            if rr is not None:
                lines.append("## 复习规律分析")
                lines.append("")
                lines.append(f"- **复习占比**: 理论内容的 {rr}% 有配套复习")
                rg = da.get("review_gap", "")
                if rg:
                    lines.append(f"- **复习间隔**: {rg}")
                suggest = "✅ 复习比例较高，保持节奏" if rr >= 30 else "💡 建议增加复习，目标达到理论内容的 30%"
                lines.append(f"- **建议**: {suggest}")
                lines.append("")

            # 练习正确率
            ea = da.get("exercise_accuracy")
            if ea is not None:
                mark = "✅" if ea >= 80 else "🟡" if ea >= 60 else "🔴"
                lines.append("## 练习正确率")
                lines.append("")
                lines.append(f"- **正确率**: {ea}% {mark}")
                if ea < 60:
                    lines.append("- 💡 建议回顾基础概念后再做题")
                elif ea >= 80:
                    lines.append("- ✅ 掌握良好，可以进入下一主题")
                lines.append("")
    except Exception as e:
        _log(f"detailed analysis failed: {e}")

    return "\n".join(lines)


# ── CLI 入口 ──────────────────────────────────────



CSV_FIELD_ORDER = [
    "date",
    "weekday",
    "created_at",
    "type",
    "record_id",
    "duration_hours",
    "duration_source",
    "blocks",
    "content",
    "category",
    "plan_id",
    "stuck_point",
    "next_start",
    "status",
    "mastery",
    "material_type",
    "action_type",
    "sleep_hours",
    "exercise_correct",
    "exercise_total",
    "status_done",
    "status_green",
    "status_blocked",
    "status_next",
    "status_must",
    "status_should",
    "status_could",
    "v7_task_ref",
    "estimate_minutes",
    "must_status",
    "variance_reason",
    "task_mode",
    "support_level",
    "rest_reason",
    "notes",
]


def _csv_value(value):
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return ";".join(str(item) for item in value)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return value


def export_csv(records: list[dict] | None = None) -> str:
    """将记录转换为 UTF-8 CSV 文本，不执行文件写入。"""
    import csv
    import io

    if records is None:
        records = load_records()

    extra_fields = sorted(
        {
            field
            for record in records
            if isinstance(record, dict)
            for field in record
            if isinstance(field, str) and field not in CSV_FIELD_ORDER
        }
    )
    fieldnames = [*CSV_FIELD_ORDER, *extra_fields]
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    for record in records:
        writer.writerow({field: _csv_value(record.get(field)) for field in fieldnames})
    return output.getvalue()
if __name__ == "__main__":
    # 兼容历史命令：python -m study_trace.analyze [命令]。
    # 解析逻辑仍只保留在 study_trace.__main__。
    import sys as _sys

    from study_trace.__main__ import main as _main

    _main(["analyze", *_sys.argv[1:]], analyze_default="status")
