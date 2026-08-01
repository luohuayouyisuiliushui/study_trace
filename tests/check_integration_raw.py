"""集成测试：端到端全流程 + 边界值测试"""
import atexit
import os
import sys, json, tempfile
sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path
from study_trace import storage
from study_trace.analyze import (get_overview, get_report, summarize_records,
                                   get_detailed_analysis, set_summary_file)
from study_trace.profile import calculate_completeness
from tools.smoke_learning_loop import run_smoke

_temp_root = tempfile.TemporaryDirectory(prefix="study_trace_raw_integration_")
tmp = Path(_temp_root.name).resolve()
print(f"TEST_TEMP_ROOT={tmp}")

def _cleanup_owned_temp_root():
    """Clean only the temporary root this script created and report the result."""
    try:
        _temp_root.cleanup()
    except OSError as exc:
        print(f"TEST_TEMP_ROOT_CLEANUP=failed: {exc}")
        return
    print(f"TEST_TEMP_ROOT_CLEANUP={'confirmed' if not tmp.exists() else 'failed'}")


atexit.register(_cleanup_owned_temp_root)

storage.set_data_dir(tmp / "data")
set_summary_file(tmp / "data" / "summary.json")

passed = 0
failed = 0

def check(label, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print(f"  ✅ {label}")
    else:
        failed += 1
        print(f"  ❌ {label}: {detail}")

# ──── 1. 空系统全流程 ────
print("\n=== 1. 空系统全流程 ===")
records = storage.load_all()
check("空记录加载", records == [])

overview = get_overview(records)
check("空系统 overview", overview["total_records"] == 0)

report = get_report(records)
check("空系统 report 生成", "# 📊" in report)
check("report 含概览", "概览" in report)

da = get_detailed_analysis(records)
check("空系统 detailed_analysis", da == {})

ci = calculate_completeness(records)
check("空系统完整度=0", ci["completeness"] == 0.0)

# ──── 2. 添加多种类型记录 ────
print("\n=== 2. 多种类型记录 ===")

# 学习记录 - 含所有新字段（新版数组格式）
storage.add_record({
    "type": "study", "duration_hours": 2.5, "blocks": [1, 2],
    "content": "epoll 学习", "category": "理论 | 编码",
    "stuck_point": "ET/LT 模式区别", "next_start": "继续epoll",
    "mastery": 3, "material_type": ["教材/文档", "编码练习"],
    "action_type": ["阅读", "跟敲代码"],
    "sleep_hours": 7.0, "exercise_correct": 6, "exercise_total": 8,
})
records = storage.load_all()
check("记录+1", len(records) == 1)

# 休息记录
storage.add_record({"type": "rest", "rest_reason": "太累了"})
records = storage.load_all()
check("记录+2", len(records) == 2)

# 学习记录 - 最低字段
storage.add_record({
    "type": "study", "duration_hours": None, "blocks": [],
    "content": "", "category": "", "stuck_point": "",
})
records = storage.load_all()
check("记录+3（极简）", len(records) == 3)

# ──── 3. 验证各字段正确保存 ────
print("\n=== 3. 字段完整性验证 ===")
r0 = records[2]  # 第一条（最新在最前）
check("mastery 保存", r0.get("mastery") == 3)
check("material_type 保存（数组）", r0.get("material_type") == ["教材/文档", "编码练习"])
check("action_type 保存（数组）", r0.get("action_type") == ["阅读", "跟敲代码"])
check("sleep_hours 保存", r0.get("sleep_hours") == 7.0)
check("exercise_correct 保存", r0.get("exercise_correct") == 6)
check("exercise_total 保存", r0.get("exercise_total") == 8)
check("category 多选保存", "理论" in r0.get("category", ""))
check("plan_id 默认为空", r0.get("plan_id") is None)

# ──── 4. report 各章节完整性 ────
print("\n=== 4. 报告章节完整性 ===")
report = get_report(records)
# 注：最新记录（最小记录）content 为空，所以"学习内容"章节省略
sections = ["概览", "卡点追踪", "画像完整度", "学习趋势", "学习风格分析", "复习规律分析"]
for sec in sections:
    check(f"report 含 {sec}", sec in report)

# 练习正确率
check("练习正确率 75%", "75" in report)
# 卡点
check("卡点追踪含 ET/LT", "ET/LT" in report)

# ──── 5. summarize_records 扩展字段 ────
print("\n=== 5. 摘要聚合 ===")
summary = summarize_records(records, "测试")
check("mastery_avg", summary.get("mastery_avg") == 3.0)
check("material_distribution", "教材/文档" in summary.get("material_distribution", {}))
check("action_type_distribution", "阅读" in summary.get("action_type_distribution", {}))
check("sleep_avg", summary.get("sleep_avg") == 7.0)

# ──── 6. detailed_analysis ────
print("\n=== 6. 增强分析 ===")
da = get_detailed_analysis(records)
check("daily_trend 7天", len(da.get("daily_trend", [])) == 7)
check("learning_style 非空", da.get("learning_style"))
check("exercise_accuracy 75%", da.get("exercise_accuracy") == 75.0)

# ──── 7. 极限值 ────
print("\n=== 7. 极限值 ===")
# 超大 duration
storage.add_record({
    "type": "study", "duration_hours": 99999, "blocks": [1, 2, 3, 4, 5, 6],
    "content": "极限测试", "category": "编码",
})
r2 = storage.load_all()[0]
check("超大 duration 不崩溃", r2["duration_hours"] == 99999)

# 纯 rest 系统
storage.set_data_dir(tmp / "data_rest")
storage.add_record({"type": "rest", "rest_reason": "假期"})
rest_records = storage.load_all()
report = get_report(rest_records)
check("纯 rest 报告不崩溃", "# 📊" in report)

# ──── 8. 数据持久化 ────
print("\n=== 8. 数据持久化 ===")
storage.set_data_dir(tmp / "data")
saved = storage.load_all()
check("数据持久化: 共4条记录", len(saved) == 4)
check("类型正确: study", sum(1 for r in saved if r["type"] == "study") == 3)
check("类型正确: rest", sum(1 for r in saved if r["type"] == "rest") == 1)

# ──── 9. 阶段二任务能力试点闭环 ────
print("\n=== 9. 隔离任务能力试点 ===")
pilot = run_smoke(tmp / "pilot", today="2026-08-01")
check("canonical schema v5", pilot["canonical_schema_version"] == 5)
check("runtime schema v4", pilot["runtime_schema_version"] == 4)
check("目录投影哈希匹配", pilot["projection_hash_matches"] is True)
check(
    "T0-01 capability action",
    pilot["initial_action_id"] == "task:phase2-t0-01:r2:capability-gate",
)
check("v2 确认记录", pilot["record"]["authority"] == "confirmed_closeout_v2")
check("T0-02 回到 legacy", pilot["next_execution_model"] == "checkpoint-closure-v1")
check("次日两维复习", set(pilot["review_dimensions"]) == {"theory", "practice"})
check(
    "smoke 后恢复隔离数据目录",
    storage.get_data_dir().resolve() == (tmp / "data").resolve(),
)

print(f"\n{'='*40}")
print(f"通过: {passed}, 失败: {failed}, 总计: {passed+failed}")
if failed > 0:
    print("❌ 有失败项")
    exit(1)
else:
    print("✅ 全部通过")
