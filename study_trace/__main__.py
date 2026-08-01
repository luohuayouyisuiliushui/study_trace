"""study_trace 的统一命令行入口。"""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path
from typing import Sequence


# GBK 终端下确保 UTF-8 输出不会 crash。
_ENC = {"encoding": "utf-8", "errors": "replace"}
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(**_ENC)
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(**_ENC)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


ANALYSIS_COMMANDS = {
    "status",
    "weekly",
    "monthly",
    "trends",
    "summary",
    "syllabus",
    "report",
    "plan",
    "plan-export",
    "export",
}

HELP = """\
用法：
  python -m study_trace                         打开每日学习问卷
  python -m study_trace status|weekly|monthly   运行分析命令
  python -m study_trace report|plan|plan-export 生成报告或计划概览
  python -m study_trace export --format csv -o records.csv
  python -m study_trace analyze [命令]           兼容旧版分析入口
  python -m study_trace log --content "xxx" --hours 2
  python -m study_trace checkin                  启动逐题对话式记录
  python -m study_trace checkin --questions --type study --record-date 2026-07-21
  python -m study_trace validate                数据完整性校验

CLI 快速记录：
  python -m study_trace log --content "学习内容" --hours 2
  python -m study_trace log -c "内容" -t 1.5 -s 流畅 --category "编码 | 项目"
   估时校准：--estimate 90 --v7-task-ref phase1-week1 --must-status done
   任务标注：--task-mode 挑战 --support-level 独立
  STATUS 收尾：--status-next "继续验证" --status-should "补充测试" --status-could "整理笔记"

对话式记录：
  checkin 只收集明确回答，先展示草稿；输入“确认保存”后才写入。
"""


def _cmd_web(argv: Sequence[str]) -> None:
    """Start or reuse the loopback-only Web application."""
    from study_trace import web_launcher

    parser = argparse.ArgumentParser(prog="python -m study_trace web")
    parser.add_argument("--no-open", action="store_true")
    parsed = parser.parse_args(list(argv))
    web_launcher.run_web(open_browser=not parsed.no_open)


def _cmd_validate() -> None:
    """检查当前记录的模式错误和常见数据质量问题。"""
    from collections import Counter

    from study_trace.storage import load_all, validate_record

    records = load_all()
    issues: list[str] = []
    dates: Counter[str] = Counter()
    for index, record in enumerate(records):
        date = record.get("date", "?")
        dates[date] += 1
        issues.extend(validate_record(record, index))

        content = record.get("content", "")
        duration = record.get("duration_hours")
        if (
            record.get("type") == "study"
            and not str(content).strip()
            and not duration
            and not record.get("blocks")
        ):
            issues.append(f"[{index}] {date}: 空学习记录（无内容/时长/学习块）")
        if isinstance(duration, (int, float)) and not isinstance(duration, bool) and duration > 12:
            issues.append(f"[{index}] {date}: 时长 {duration}h 异常（超过 12h）")
        if "record_id" not in record:
            issues.append(f"[{index}] {date}: 缺少 record_id（旧记录，不影响功能）")

    for date, count in dates.items():
        if count > 1:
            issues.append(f"{date}: 同日 {count} 条记录（可能有重复）")

    if issues:
        print(f"发现 {len(issues)} 个问题：")
        for issue in issues:
            print(f"  - {issue}")
    else:
        print("数据校验通过，无异常。")
    print(f"共计 {len(records)} 条记录。")


def _cmd_log(argv: Sequence[str]) -> None:
    """通过 CLI 写入一条学习记录。"""
    from study_trace.storage import (
        ACTION_OPTIONS,
        MATERIAL_OPTIONS,
        MAX_BLOCK,
        SUPPORT_LEVEL_OPTIONS,
        TASK_MODE_OPTIONS,
        add_record,
        load_all,
        write_marker,
    )

    def non_negative_float(value: str) -> float:
        try:
            parsed = float(value)
        except ValueError as exc:
            raise argparse.ArgumentTypeError("必须是数字") from exc
        if parsed < 0 or not float("-inf") < parsed < float("inf"):
            raise argparse.ArgumentTypeError("必须是有限的非负数")
        return parsed

    def non_negative_int(value: str) -> int:
        try:
            parsed = int(value)
        except ValueError as exc:
            raise argparse.ArgumentTypeError("必须是整数") from exc
        if parsed < 0:
            raise argparse.ArgumentTypeError("不能为负数")
        return parsed

    def block_number(value: str) -> int:
        parsed = non_negative_int(value)
        if not 1 <= parsed <= MAX_BLOCK:
            raise argparse.ArgumentTypeError(f"学习块编号必须在 1-{MAX_BLOCK} 之间")
        return parsed

    def option_list(value: str, allowed: list[str], label: str) -> list[str]:
        values = [item.strip() for item in value.split(",") if item.strip()]
        unknown = [item for item in values if item not in allowed]
        if unknown:
            raise argparse.ArgumentTypeError(
                f"{label}包含不支持的值: {', '.join(unknown)}"
            )
        return values

    parser = argparse.ArgumentParser(prog="python -m study_trace log", description="快速记录学习日志")
    parser.add_argument("--content", "-c", default="", help="学习内容")
    parser.add_argument("--hours", "-t", type=non_negative_float, default=None, help="学习时长（小时）")
    parser.add_argument("--status", "-s", default="一般", choices=["流畅", "一般", "吃力", "不想学"], help="学习状态")
    parser.add_argument("--category", default="", help="类别（如 编码 | 项目）")
    parser.add_argument("--stuck", default="", help="卡点描述")
    parser.add_argument("--blocks", "-b", type=block_number, nargs="+", default=[], help="学习块编号（如 1 2 3）")
    parser.add_argument("--sleep", type=non_negative_float, default=None, help="前晚睡眠时长（小时）")
    parser.add_argument("--mastery", type=int, choices=range(1, 6), default=None, help="自评掌握度 1-5")
    parser.add_argument("--material", default="", help="学习材料类型，多个值用英文逗号分隔")
    parser.add_argument("--action", default="", help="学习动作，多个值用英文逗号分隔")
    parser.add_argument("--v7-task-ref", default="", help="学习计划 v7 任务引用（不替代 plan_id）")
    parser.add_argument("--estimate", "--estimate-minutes", dest="estimate_minutes", type=non_negative_int, default=None, help="预估用时（分钟）")
    parser.add_argument("--must-status", default="", choices=["done", "partial", "deferred", "blocked"], help="Must 结果")
    parser.add_argument("--variance-reason", default="", help="实际与预估偏差原因")
    parser.add_argument("--task-mode", choices=TASK_MODE_OPTIONS, default=None, help="任务模式：稳固或挑战")
    parser.add_argument("--support-level", choices=SUPPORT_LEVEL_OPTIONS, default=None, help="支持层级：独立、查文档或与 AI 协作")
    parser.add_argument("--status-done", default="", help="今日完成内容")
    parser.add_argument("--status-green", default="", help="可运行证据")
    parser.add_argument("--status-blocked", default="", help="今日阻塞")
    parser.add_argument("--status-next", default="", help="下一步起点")
    parser.add_argument("--status-must", default="", help="明日必须")
    parser.add_argument("--status-should", default="", help="明日应该")
    parser.add_argument("--status-could", default="", help="明日可选")
    parser.add_argument("--notes", default="", help="备注")
    parsed = parser.parse_args(list(argv))

    if len(parsed.blocks) != len(set(parsed.blocks)):
        parser.error("--blocks 不能包含重复编号")

    try:
        material = option_list(parsed.material, MATERIAL_OPTIONS, "--material") or None
        action = option_list(parsed.action, ACTION_OPTIONS, "--action") or None
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))

    records = load_all()
    today = datetime.date.today().strftime("%Y-%m-%d")
    existing_today = [
        record
        for record in records
        if record.get("date") == today
        and record.get("type") == "study"
        and isinstance(record.get("duration_hours"), (int, float))
        and not isinstance(record.get("duration_hours"), bool)
        and record["duration_hours"] > 0
    ]
    if existing_today and parsed.hours is not None and parsed.hours > 0:
        existing_hours = sum(record["duration_hours"] for record in existing_today)
        print(
            f"警告：今日已有 {len(existing_today)} 条学习记录（共 {existing_hours}h），"
            f"新增 {parsed.hours}h 后总时长可能重复。"
        )

    record = {
        "type": "study",
        "duration_hours": parsed.hours,
        "blocks": sorted(parsed.blocks),
        "content": parsed.content,
        "category": parsed.category,
        "stuck_point": parsed.stuck or "无",
        "next_start": "",
        "status": parsed.status,
        "mastery": parsed.mastery,
        "material_type": material,
        "action_type": action,
        "sleep_hours": parsed.sleep,
        "exercise_correct": None,
        "exercise_total": None,
        "v7_task_ref": parsed.v7_task_ref or None,
        "estimate_minutes": parsed.estimate_minutes,
        "must_status": parsed.must_status,
        "variance_reason": parsed.variance_reason or None,
        "task_mode": parsed.task_mode,
        "support_level": parsed.support_level,
        "status_done": parsed.status_done,
        "status_green": parsed.status_green,
        "status_blocked": parsed.status_blocked,
        "status_next": parsed.status_next,
        "status_must": parsed.status_must,
        "status_should": parsed.status_should,
        "status_could": parsed.status_could,
        "rest_reason": "",
        "notes": parsed.notes,
    }
    add_record(record)
    try:
        write_marker()
    except Exception:
        pass
    print(f"已记录：{today} - {parsed.content or '(无内容)'}")


def _cmd_checkin(argv: Sequence[str]) -> None:
    """运行逐题对话式记录，或输出给外部 agent 的问题结构。"""
    from study_trace.dialogue import (
        DialogueCheckin,
        DialogueCheckinError,
        get_question_schema,
    )

    def non_negative_float(value: str) -> float:
        try:
            parsed = float(value)
        except ValueError as exc:
            raise argparse.ArgumentTypeError("必须是数字") from exc
        if parsed < 0 or not float("-inf") < parsed < float("inf"):
            raise argparse.ArgumentTypeError("必须是有限的非负数")
        return parsed

    def iso_date(value: str) -> str:
        try:
            return datetime.date.fromisoformat(value).isoformat()
        except ValueError as exc:
            raise argparse.ArgumentTypeError("必须是 YYYY-MM-DD 日期") from exc

    parser = argparse.ArgumentParser(
        prog="python -m study_trace checkin",
        description="逐题收集事实、展示草稿，并在明确确认后保存学习记录",
    )
    parser.add_argument(
        "--questions",
        action="store_true",
        help="输出 JSON 问题结构，供外部聊天 agent 逐项提问",
    )
    parser.add_argument(
        "--type",
        dest="record_type",
        choices=["study", "rest"],
        help="与 --questions 一起指定已明确的记录类型",
    )
    parser.add_argument(
        "--assistant-hours",
        type=non_negative_float,
        default=None,
        help="与 --questions 一起提供已知的 study-assistant 今日时长",
    )
    parser.add_argument(
        "--record-date",
        type=iso_date,
        default=None,
        help="与 --questions 一起提供已明确的 YYYY-MM-DD 记录日期",
    )
    parser.add_argument(
        "--details",
        action="store_true",
        help="终端模式下继续逐项询问状态、分类、睡眠等可选字段",
    )
    parsed = parser.parse_args(list(argv))

    if parsed.questions:
        if parsed.record_date is not None and parsed.record_type is None:
            parser.error("--record-date 需要同时提供 --type")
        answers = {"type": parsed.record_type} if parsed.record_type else {}
        if parsed.record_date is not None:
            answers["record_date"] = parsed.record_date
        schema = get_question_schema(
            answers or None,
            assistant_hours=parsed.assistant_hours,
        )
        print(json.dumps(schema, ensure_ascii=False, indent=2))
        return

    if (
        parsed.record_type is not None
        or parsed.assistant_hours is not None
        or parsed.record_date is not None
    ):
        parser.error("--type、--record-date 和 --assistant-hours 只能与 --questions 一起使用")

    assistant_hours = _get_today_assistant_hours()

    checkin = DialogueCheckin(assistant_hours=assistant_hours)
    while True:
        answers = checkin.answers
        question = next(
            (
                item
                for item in checkin.questions()
                if item.key not in answers and (item.required or parsed.details)
            ),
            None,
        )
        if question is None:
            break

        print(f"\n{question.prompt}")
        if question.key == "assistant_time_relation":
            print(f"study-assistant 今日已有 {assistant_hours:g}h 计时。")
        if question.choices:
            print("可选：" + " / ".join(question.choices))
        try:
            raw = input("> ")
        except EOFError:
            print("\n未收到完整回答，草稿未保存。")
            return

        try:
            if not raw.strip() and question.required:
                print("这项需要明确回答；不确定时请直接说明你知道的事实。")
                continue
            value = _parse_checkin_terminal_value(question.key, raw)
            checkin.answer(question.key, value)
        except DialogueCheckinError as exc:
            print(f"输入未采用：{exc}")

    review = checkin.review()
    if not review["ready"]:  # 防御性分支，正常循环不会到达这里。
        print("仍有未回答的必填项：" + "、".join(review["missing"]))
        return

    print("\n草稿（仅含你明确回答的字段）：")
    print(json.dumps(review["record"], ensure_ascii=False, indent=2))
    for warning in review["warnings"]:
        print("提醒：" + warning)

    try:
        confirmation = input("草稿正确才输入“确认保存”；其他输入会取消：").strip()
    except EOFError:
        confirmation = ""
    if confirmation != "确认保存":
        print("草稿未保存。")
        return

    checkin.save(confirmed=True)
    print("已保存对话式记录。")


def _get_today_assistant_hours() -> float | None:
    """只读获取 assistant 今日计时；失败时不阻断手工对话录入。"""
    try:
        from study_trace.syllabus import get_today_assistant_time

        value = get_today_assistant_time().get("hours")
        if (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and value > 0
        ):
            return float(value)
    except Exception:
        pass
    return None


def _parse_checkin_terminal_value(key: str, raw: str):
    """将终端中的显式输入转换为对话模块要求的结构化值。"""
    value = raw.strip()
    if not value:
        return None

    if key == "type":
        aliases = {
            "学习": "study",
            "学习了": "study",
            "study": "study",
            "1": "study",
            "休息": "rest",
            "休息日": "rest",
            "rest": "rest",
            "2": "rest",
        }
        return aliases.get(value.lower(), value)

    if key == "record_date":
        if value.lower() in {"今天", "today"}:
            return datetime.date.today().isoformat()
        return value

    if key in {"duration_hours", "sleep_hours"}:
        if value in {"未记录", "不确定", "跳过"}:
            return None
        try:
            return float(value.removesuffix("小时").removesuffix("h").strip())
        except ValueError as exc:
            raise DialogueCheckinError(f"{key} 需要数字、未记录或跳过") from exc

    if key == "estimate_minutes":
        if value in {"未记录", "不确定", "跳过", "事后估算"}:
            return None
        try:
            return int(value.removesuffix("分钟").removesuffix("min").strip())
        except ValueError as exc:
            raise DialogueCheckinError(
                "estimate_minutes 需要开始前的整数分钟数或跳过"
            ) from exc

    if key == "blocks":
        if value in {"无", "未记录", "跳过"}:
            return []
        try:
            return [int(part) for part in value.replace("，", ",").replace(",", " ").split()]
        except ValueError as exc:
            raise DialogueCheckinError("学习块请用空格或逗号分隔编号") from exc

    if key == "mastery":
        if value in {"未记录", "不确定", "跳过"}:
            return None
        try:
            return int(value)
        except ValueError as exc:
            raise DialogueCheckinError("掌握度需要 1-5 的整数") from exc

    if key in {"material_type", "action_type"}:
        if value in {"无", "未记录", "跳过"}:
            return []
        return [
            item.strip()
            for item in value.replace("，", ",").split(",")
            if item.strip()
        ]

    if key == "assistant_time_relation":
        aliases = {
            "同一段": "same",
            "重叠": "same",
            "same": "same",
            "1": "same",
            "互不重叠": "separate",
            "不重叠": "separate",
            "separate": "separate",
            "2": "separate",
            "不确定": "unknown",
            "无法确认": "unknown",
            "unknown": "unknown",
            "3": "unknown",
        }
        return aliases.get(value.lower(), value)

    if key == "must_status":
        aliases = {
            "完成": "done",
            "已完成": "done",
            "done": "done",
            "部分完成": "partial",
            "部分": "partial",
            "partial": "partial",
            "延期": "deferred",
            "推迟": "deferred",
            "deferred": "deferred",
            "阻塞": "blocked",
            "卡住": "blocked",
            "blocked": "blocked",
            "无": None,
            "未记录": None,
            "跳过": None,
        }
        return aliases.get(value.lower(), value)

    return value


def _build_analysis_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m study_trace",
        description="study_trace 学习数据分析工具",
    )
    sub = parser.add_subparsers(dest="command", required=True, help="分析命令")
    status_parser = sub.add_parser("status", help="当前状态快照 (JSON)")
    status_parser.add_argument(
        "--days", type=int, default=None,
        help="最近 N 个自然日的状态（如 --days 7），默认全部记录",
    )
    sub.add_parser("weekly", help="本周 vs 上周对比 (JSON)")
    sub.add_parser("monthly", help="本月 vs 上月对比 (JSON)")
    sub.add_parser("trends", help="过去 4 周趋势 (JSON)")
    sub.add_parser("summary", help="全量摘要 (JSON)")
    sub.add_parser("syllabus", help="study-assistant 知识点树 (文本)")
    report_parser = sub.add_parser("report", help="生成周报 Markdown")
    report_parser.add_argument("--full", action="store_true", help="兼容参数，当前与标准 report 相同")
    sub.add_parser("plan", help="学习计划 v7 进度 (文本+JSON)")
    plan_export_parser = sub.add_parser("plan-export", help="将 plan_v7.json 导出为 Markdown 概览")
    plan_export_parser.add_argument("--output", "-o", default=None, help="输出文件路径（默认 stdout）")
    export_parser = sub.add_parser("export", help="导出学习记录")
    export_parser.add_argument("--format", choices=["csv"], default="csv", help="导出格式")
    export_parser.add_argument("--output", "-o", default=None, help="输出文件路径（默认 stdout）")
    return parser


def _write_report(
    report: str,
    *,
    output_dir: Path | None = None,
    generated_at: datetime.datetime | None = None,
) -> Path:
    """保存报告并避免覆盖同一分钟内的既有版本。"""
    if output_dir is None:
        # 与主记录、日志和 marker 使用同一运行时根目录，避免隔离 CLI
        # 调用把报告写回真实项目目录。
        from study_trace.storage import LOG_DIR

        log_dir = LOG_DIR
    else:
        log_dir = output_dir
    log_dir.mkdir(parents=True, exist_ok=True)
    timestamp = (generated_at or datetime.datetime.now()).strftime("%Y%m%d_%H%M")
    report_file = log_dir / f"学习周报_{timestamp}.md"
    suffix = 2
    while report_file.exists():
        report_file = log_dir / f"学习周报_{timestamp}_{suffix}.md"
        suffix += 1
    report_file.write_text(report, encoding="utf-8")
    return report_file


def _write_csv(csv_text: str, output_path: str) -> Path:
    """写入可被 Excel 直接识别的 UTF-8 CSV 文件。"""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(csv_text, encoding="utf-8-sig")
    return path


def _run_analysis_cli(argv: Sequence[str], *, default_command: str) -> None:
    from study_trace import analyze

    parser = _build_analysis_parser()
    parsed = parser.parse_args(list(argv) or [default_command])
    command = parsed.command

    if command == "status":
        if parsed.days is not None:
            from study_trace import analyze as _analyze

            today = datetime.date.today()
            start = today - datetime.timedelta(days=parsed.days)
            all_records = _analyze.load_records()
            filtered = _analyze.records_in_range(
                all_records,
                start.isoformat(),
                (today + datetime.timedelta(days=1)).isoformat(),
            )
            result = analyze.get_status(records=filtered)
        else:
            result = analyze.get_status()
    elif command == "weekly":
        result = analyze.get_weekly()
    elif command == "monthly":
        result = analyze.get_monthly()
    elif command == "trends":
        result = analyze.get_trends()
    elif command == "summary":
        result = analyze.build_summary()
    elif command == "syllabus":
        print(analyze.get_syllabus()["syllabus_text"])
        return
    elif command == "report":
        report = analyze.get_report()
        print(report)
        report_file = _write_report(report)
        print(f"\n报告已保存至: {report_file}")
        return
    elif command == "plan":
        from study_trace.plan_progress import format_plan_summary, get_plan_progress

        print(format_plan_summary())
        print(json.dumps(get_plan_progress(), ensure_ascii=False, indent=2))
        return
    elif command == "plan-export":
        from study_trace.plan_progress import export_plan_markdown

        markdown = export_plan_markdown()
        output_path = parsed.output
        if output_path:
            path = Path(output_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(markdown, encoding="utf-8")
            print(f"已导出到: {path.resolve()}")
        else:
            print(markdown)
        return
    elif command == "export":
        csv_text = analyze.export_csv()
        if parsed.output:
            path = _write_csv(csv_text, parsed.output)
            print(f"已导出：{path.resolve()}")
        else:
            sys.stdout.write(csv_text)
        return
    else:  # pragma: no cover - argparse keeps this unreachable.
        parser.error(f"未知指令: {command}")
        return

    print(json.dumps(result, ensure_ascii=False, indent=2))


def _run_gui() -> None:
    """启动 GUI 问卷，并记录未处理异常。"""
    try:
        from study_trace.gui import StudyForm

        result = StudyForm().show()
        if isinstance(result, dict) and "date" in result and "type" in result:
            print(f"已记录：{result['date']} ({result['type']})")
        else:
            print("用户取消")
    except Exception as exc:
        import traceback

        message = f"GUI 异常: {exc}\n{traceback.format_exc()}"
        print(message, file=sys.stderr)
        from study_trace.storage import _log

        _log(message)
        raise


def main(argv: Sequence[str] | None = None, *, analyze_default: str = "summary") -> None:
    """Dispatch commands; no arguments starts the local Web application."""
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        _cmd_web([])
        return

    command = args[0]
    if command in {"--help", "-h", "help"}:
        print(HELP)
        return
    if command == "web":
        _cmd_web(args[1:])
        return
    if command == "desktop":
        if len(args) != 1:
            raise SystemExit("desktop does not accept arguments")
        _run_gui()
        return

    if command == "validate":
        _cmd_validate()
        return
    if command == "log":
        _cmd_log(args[1:])
        return
    if command == "checkin":
        _cmd_checkin(args[1:])
        return
    if command == "analyze":
        _run_analysis_cli(args[1:], default_command=analyze_default)
        return
    _run_analysis_cli(args, default_command="status")


if __name__ == "__main__":
    main()
