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
    "overview",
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
  python -m study_trace                         打开阶段二每日 Dashboard
  python -m study_trace web [--no-open]         启动本机 Web 应用
  python -m study_trace desktop                 打开 Tkinter Dashboard
  python -m study_trace overview|weekly|monthly 运行分析命令
  python -m study_trace report|plan|plan-export 生成报告或计划概览
  python -m study_trace export --format csv -o records.csv
  python -m study_trace analyze [命令]           兼容旧版分析入口
  python -m study_trace log --content "xxx" --hours 2
  python -m study_trace checkin                  启动逐题对话式记录
  python -m study_trace checkin --questions --type study --record-date 2026-07-21
  python -m study_trace daily-plan --readiness normal --stop-at 22:10
  python -m study_trace timer start|pause|resume|stop|status --json
  python -m study_trace closeout prepare
  python -m study_trace closeout save --draft <path> --confirm ...
  python -m study_trace verify --format json       只读验证当前动作证据
  python -m study_trace review list --json          查看 1/3/7/14/30 自适应复习队列
  python -m study_trace migrate-legacy
  python -m study_trace validate                数据完整性校验

CLI 快速记录：
  python -m study_trace log --content "学习内容" --hours 2
  python -m study_trace log -c "内容" -t 1.5 --category "编码 | 项目"
   估时校准：--estimate 90 --v7-task-ref phase1-week1 --outcome partial
   任务标注：--task-mode 挑战 --support-level 独立

对话式记录：
  checkin 只收集明确回答，先展示草稿；输入“确认保存”后才写入。

阶段二执行卡：
  daily-plan 只读联动 v7、study_trace 和 study-assistant，不自动推进或写回。
  每次只给首个未闭环动作；精力高低不改变顺序，完成后刷新即可继续。
"""


def _cmd_web(argv: Sequence[str]) -> None:
    """Start or reuse the loopback-only Web application."""
    from study_trace import web_launcher

    parser = argparse.ArgumentParser(prog="python -m study_trace web")
    parser.add_argument("--no-open", action="store_true", help="启动服务但不打开浏览器")
    parsed = parser.parse_args(list(argv))
    web_launcher.run_web(open_browser=not parsed.no_open)


def _cmd_daily_plan(argv: Sequence[str]) -> None:
    """生成只读的阶段二今日执行卡。"""
    from study_trace.application import daily as service
    from study_trace.daily_plan import (
        DailyPlanError,
        format_json,
        format_markdown,
    )

    parser = argparse.ArgumentParser(
        prog="python -m study_trace daily-plan",
        description="读取三套系统，生成阶段二的单步执行卡（不写入任何数据）",
    )
    parser.add_argument("--date", default=None, help="计划日期 YYYY-MM-DD，默认今天")
    parser.add_argument(
        "--readiness", choices=["low", "normal", "high"], default=None,
        help="当天睡眠/精力状态",
    )
    parser.add_argument("--stop-at", default=None, help="可选最晚收尾时间 HH:MM，不是时长估计")
    parser.add_argument("--track", choices=["required", "enhancement"], default="required", help="必修或增强轨道")
    parser.add_argument("--task", default=None, help="显式指定 phase2 任务 id")
    parser.add_argument("--catalog", default=None, help="任务图文件或学习计划 v7 目录")
    parser.add_argument("--format", choices=["markdown", "json"], default="markdown")
    parser.add_argument("--interactive", action="store_true", help="询问当天精力和最晚收尾时间")
    parsed = parser.parse_args(list(argv))
    if parsed.interactive:
        def ask_choice(prompt: str, choices: dict[str, object], default: str | None = None):
            while True:
                answer = input(prompt).strip()
                if not answer and default is not None:
                    answer = default
                if answer in choices:
                    return choices[answer]
                print(f"请输入：{', '.join(choices)}")

        if parsed.readiness is None:
            parsed.readiness = ask_choice(
                "睡眠/精力（1=low, 2=normal, 3=high，默认2）: ",
                {"1": "low", "2": "normal", "3": "high"},
                "2",
            )
        if parsed.stop_at is None:
            parsed.stop_at = input("最晚几点收尾（HH:MM，可留空）: ").strip() or None
    try:
        plan = service.get_daily_plan(
            date=parsed.date,
            readiness=parsed.readiness,
            stop_at=parsed.stop_at,
            track=parsed.track,
            task_override=parsed.task,
            catalog_path=parsed.catalog,
        )
    except (DailyPlanError, ValueError) as error:
        parser.error(str(error))
        return
    sys.stdout.write(format_json(plan) if parsed.format == "json" else format_markdown(plan))


def _cmd_timer(argv: Sequence[str]) -> None:
    """Control the persistent study_trace focus timer."""
    from study_trace import session_timer
    from study_trace.application import timer as service
    from study_trace.daily_plan import DailyPlanError

    parser = argparse.ArgumentParser(prog="python -m study_trace timer")
    sub = parser.add_subparsers(dest="action", required=True)
    start_parser = sub.add_parser("start", help="启动当前检查点计时")
    start_parser.add_argument("--task", default=None, help="可选任务 id；默认取今日执行卡")
    start_parser.add_argument("--checkpoint", default=None, help="可选检查点 id；默认取今日执行卡")
    start_parser.add_argument("--stop-at", default=None, help="可选最晚收尾时间 HH:MM")
    start_parser.add_argument("--json", action="store_true", help="输出 JSON")
    for action in ("pause", "resume", "stop", "status"):
        sub.add_parser(action).add_argument("--json", action="store_true", help="输出 JSON")
    parsed = parser.parse_args(list(argv))

    try:
        if parsed.action == "start":
            result = service.start_current_timer(
                task_override=parsed.task,
                stop_at=parsed.stop_at,
                expected_checkpoint=parsed.checkpoint,
            )
        elif parsed.action == "pause":
            result = service.pause_timer()
        elif parsed.action == "resume":
            result = service.resume_timer()
        elif parsed.action == "stop":
            result = service.stop_timer()
        else:
            result = service.get_timer_status()
    except (session_timer.TimerError, DailyPlanError) as error:
        parser.error(str(error))
        return

    if parsed.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    elapsed = float(result.get("elapsed_seconds") or 0)
    print(
        f"计时器：{result.get('state', 'unknown')} | "
        f"{int(elapsed // 3600):02d}:{int(elapsed % 3600 // 60):02d}:{int(elapsed % 60):02d} | "
        f"{result.get('task_id', '-')} / {result.get('checkpoint_id', '-')}"
    )


def _cmd_closeout(argv: Sequence[str]) -> None:
    """Prepare or confirm a semi-automatic checkpoint closeout."""
    from study_trace import closeout
    from study_trace.application import closeout as service
    from study_trace.daily_plan import DailyPlanError

    parser = argparse.ArgumentParser(prog="python -m study_trace closeout")
    sub = parser.add_subparsers(dest="action", required=True)
    prepare_parser = sub.add_parser("prepare", help="生成 AI/本地提问收尾草稿")
    prepare_parser.add_argument("--no-ai", action="store_true", help="只用本地提问，不调用模型")
    prepare_parser.add_argument("--task", default=None)
    prepare_parser.add_argument("--track", choices=["required", "enhancement"], default="required")
    prepare_parser.add_argument("--catalog", default=None)
    prepare_parser.add_argument("--output", default=None)
    save_parser = sub.add_parser("save", help="明确确认后保存草稿")
    save_parser.add_argument("--draft", required=True)
    save_parser.add_argument("--catalog", default=None)
    save_parser.add_argument("--confirm", action="store_true")
    save_parser.add_argument("--outcome", choices=sorted(closeout.OUTCOMES), default=None)
    save_parser.add_argument("--summary", default=None)
    save_parser.add_argument("--blocker", default=None)
    save_parser.add_argument("--next-checkpoint", default=None)
    save_parser.add_argument("--support-level", choices=sorted(closeout.SUPPORT_LEVELS), default=None)
    save_parser.add_argument("--theory-gate-passed", action="store_true")
    save_parser.add_argument("--evidence", nargs="*", default=None)
    save_parser.add_argument("--record-date", default=None)
    parsed = parser.parse_args(list(argv))

    try:
        if parsed.action == "prepare":
            prepared = service.prepare_cli_closeout(
                use_ai=not parsed.no_ai,
                task_override=parsed.task,
                track=parsed.track,
                catalog_path=parsed.catalog,
                output=parsed.output,
            )
            payload = {**prepared, "draft_path": str(prepared["draft_path"])}
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return

        if not parsed.confirm:
            raise closeout.CloseoutError("保存需要显式传入 --confirm")
        updates = {
            "outcome": parsed.outcome,
            "outcome_summary": parsed.summary,
            "blocker": parsed.blocker,
            "next_checkpoint": parsed.next_checkpoint,
            "support_level": parsed.support_level,
            "evidence": parsed.evidence,
            "theory_gate_passed": True if parsed.theory_gate_passed else None,
        }
        receipt = service.confirm_cli_closeout(
            parsed.draft,
            updates,
            confirmed=True,
            catalog_path=parsed.catalog,
            record_date=parsed.record_date,
        )
        print(json.dumps(receipt, ensure_ascii=False, indent=2))
    except (closeout.CloseoutError, DailyPlanError, ValueError) as error:
        parser.error(str(error))


def _cmd_migrate_legacy() -> None:
    from study_trace.application import maintenance as service

    print(json.dumps(service.migrate_legacy("MIGRATE"), ensure_ascii=False, indent=2))


def _cmd_verify(argv: Sequence[str]) -> None:
    """Read and verify the current checkpoint without writing progress."""
    from study_trace.application import closeout as service
    from study_trace.daily_plan import DailyPlanError
    from study_trace.workspace import WorkspaceError

    parser = argparse.ArgumentParser(
        prog="python -m study_trace verify",
        description="只读验证当前阶段二检查点的结构化 Green 和最终任务绑定",
    )
    parser.add_argument("--catalog", default=None)
    parser.add_argument("--task", default=None)
    parser.add_argument("--checkpoint", default=None)
    parser.add_argument("--track", choices=["required", "enhancement"], default="required")
    parser.add_argument("--work-root", default=None)
    parser.add_argument("--format", choices=["text", "json"], default="text")
    parsed = parser.parse_args(list(argv))
    try:
        result = service.verify_selected_checkpoint(
            task_override=parsed.task,
            checkpoint_id=parsed.checkpoint,
            track=parsed.track,
            catalog_path=parsed.catalog,
            work_root=parsed.work_root,
        )
    except (DailyPlanError, WorkspaceError, ValueError) as error:
        parser.error(str(error))
        return

    if parsed.format == "json":
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Green: {result['status']}")
        for error in result.get("errors", []):
            print(f"- {error}")
    if result["status"] != "pass":
        raise SystemExit(1)


def _cmd_review(argv: Sequence[str]) -> None:
    """List or append confirmed review records."""
    from study_trace import review
    from study_trace.application import records as service
    from study_trace.daily_plan import DailyPlanError

    parser = argparse.ArgumentParser(prog="python -m study_trace review")
    sub = parser.add_subparsers(dest="action", required=True)
    list_parser = sub.add_parser("list", help="列出到期复习和强化项")
    list_parser.add_argument("--json", action="store_true")
    list_parser.add_argument("--catalog", default=None)
    save_parser = sub.add_parser("save", help="确认并追加一条复习记录")
    save_parser.add_argument("--source-record-id", required=True)
    save_parser.add_argument("--interval-days", required=True, type=int)
    save_parser.add_argument(
        "--result",
        required=True,
        choices=sorted(review.REVIEW_RESULTS | review.ADAPTIVE_REVIEW_RESULTS),
    )
    save_parser.add_argument("--dimension", choices=("theory", "practice"))
    save_parser.add_argument("--stage", type=int)
    save_parser.add_argument(
        "--action-kind",
        choices=("review", "reinforcement"),
        default="review",
    )
    save_parser.add_argument("--evidence", required=True, nargs="+")
    save_parser.add_argument("--record-date", default=None)
    save_parser.add_argument("--catalog", default=None)
    save_parser.add_argument("--confirm", action="store_true")
    parsed = parser.parse_args(list(argv))
    try:
        if parsed.action == "list":
            queue = service.due_reviews(catalog_path=parsed.catalog)
            if parsed.json:
                print(json.dumps(queue, ensure_ascii=False, indent=2))
            elif not queue:
                print("当前无到期复习")
            else:
                for item in queue:
                    identity = (
                        f"{item.get('task_id', '-')} / {item['dimension']}"
                        if item.get("dimension")
                        else item.get("checkpoint_id", "-")
                    )
                    print(
                        f"{item['kind']} {identity} "
                        f"第 {item['interval_days']} 天（到期 {item['due_date']}）"
                    )
            return
        saved = service.save_review(
            {
                "source_record_id": parsed.source_record_id,
                "interval_days": parsed.interval_days,
                "dimension": parsed.dimension,
                "stage": parsed.stage,
                "action_kind": parsed.action_kind,
                "result": parsed.result,
                "evidence": parsed.evidence,
                "record_date": parsed.record_date,
                "confirmed": parsed.confirm,
            },
            catalog_path=parsed.catalog,
        )
        print(json.dumps(saved, ensure_ascii=False, indent=2))
    except (DailyPlanError, ValueError) as error:
        parser.error(str(error))


def _cmd_validate() -> None:
    """检查当前记录的模式错误和常见数据质量问题。"""
    from study_trace.application import maintenance as service

    result = service.validate()
    issues = result["issues"]

    if issues:
        print(f"发现 {len(issues)} 个问题：")
        for issue in issues:
            print(f"  - {issue}")
    else:
        print("数据校验通过，无异常。")
    print(f"共计 {result['records']} 条记录。")


def _cmd_log(argv: Sequence[str]) -> None:
    """通过 CLI 写入一条学习记录。"""
    from study_trace.application import records as service
    from study_trace.storage import (
        ACTION_OPTIONS,
        MATERIAL_OPTIONS,
        MAX_BLOCK,
        SUPPORT_LEVEL_OPTIONS,
        TASK_MODE_OPTIONS,
        load_all,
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
    parser.add_argument("--category", default="", help="类别（如 编码 | 项目）")
    parser.add_argument("--stuck", default="", help="卡点描述")
    parser.add_argument("--blocks", "-b", type=block_number, nargs="+", default=[], help="学习块编号（如 1 2 3）")
    parser.add_argument("--sleep", type=non_negative_float, default=None, help="前晚睡眠时长（小时）")
    parser.add_argument("--mastery", type=int, choices=range(1, 6), default=None, help="自评掌握度 1-5")
    parser.add_argument("--material", default="", help="学习材料类型，多个值用英文逗号分隔")
    parser.add_argument("--action", default="", help="学习动作，多个值用英文逗号分隔")
    parser.add_argument("--v7-task-ref", default="", help="学习计划 v7 任务引用（不替代 plan_id）")
    parser.add_argument("--estimate", "--estimate-minutes", dest="estimate_minutes", type=non_negative_int, default=None, help="预估用时（分钟）")
    parser.add_argument("--outcome", default=None, choices=["done", "partial", "deferred", "blocked"], help="本次结果")
    parser.add_argument("--variance-reason", default="", help="实际与预估偏差原因")
    parser.add_argument("--task-mode", choices=TASK_MODE_OPTIONS, default=None, help="任务模式：稳固或挑战")
    parser.add_argument("--support-level", choices=SUPPORT_LEVEL_OPTIONS, default=None, help="支持层级：独立、查文档或与 AI 协作")
    parser.add_argument("--outcome-summary", default="", help="本次实际完成内容")
    parser.add_argument("--evidence", nargs="*", default=[], help="证据文件路径")
    parser.add_argument("--blocker", default="", help="阻塞事实")
    parser.add_argument("--next-checkpoint", default="", help="下一检查点")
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

    service.create_ordinary_record({
        "type": "study",
        "duration_hours": parsed.hours,
        "blocks": sorted(parsed.blocks),
        "content": parsed.content,
        "category": parsed.category,
        "stuck_point": parsed.stuck or "无",
        "next_start": "",
        "mastery": parsed.mastery,
        "material_type": material,
        "action_type": action,
        "sleep_hours": parsed.sleep,
        "v7_task_ref": parsed.v7_task_ref or None,
        "estimate_minutes": parsed.estimate_minutes,
        "outcome": parsed.outcome,
        "variance_reason": parsed.variance_reason or None,
        "task_mode": parsed.task_mode,
        "support_level": parsed.support_level,
        "outcome_summary": parsed.outcome_summary,
        "evidence": parsed.evidence,
        "blocker": parsed.blocker,
        "next_checkpoint": parsed.next_checkpoint,
        "rest_reason": "",
        "notes": parsed.notes,
    })
    print(f"已记录：{today} - {parsed.content or '(无内容)'}")


def _cmd_checkin(argv: Sequence[str]) -> None:
    """运行逐题对话式记录，或输出给外部 agent 的问题结构。"""
    from study_trace.application import records as service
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
        help="终端模式下继续逐项询问结果、分类、睡眠等可选字段",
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

    service.create_checkin(
        checkin.answers,
        confirmed=True,
        assistant_hours=assistant_hours,
    )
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

    if key in {"material_type", "action_type", "evidence"}:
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

    if key == "outcome":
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
    overview_parser = sub.add_parser("overview", help="当前学习概览 (JSON)")
    overview_parser.add_argument(
        "--days", type=int, default=None,
        help="最近 N 个自然日的概览（如 --days 7），默认全部记录",
    )
    sub.add_parser("weekly", help="本周 vs 上周对比 (JSON)")
    sub.add_parser("monthly", help="本月 vs 上月对比 (JSON)")
    sub.add_parser("trends", help="过去 4 周趋势 (JSON)")
    sub.add_parser("summary", help="全量摘要 (JSON)")
    sub.add_parser("syllabus", help="study-assistant 知识点树 (文本)")
    report_parser = sub.add_parser("report", help="生成周报 Markdown")
    report_parser.add_argument("--full", action="store_true", help="兼容参数，当前与标准 report 相同")
    sub.add_parser("plan", help="学习计划 v7 进度 (文本+JSON)")
    plan_check_parser = sub.add_parser("plan-check", help="只读检查 v7 Markdown 与本地进度镜像是否漂移")
    plan_check_parser.add_argument("--source-dir", default=None, help="学习计划 v7 目录（默认 C:/.a/学习计划v7）")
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
    from study_trace.application import analysis as service
    from study_trace.application import records as record_service

    parser = _build_analysis_parser()
    parsed = parser.parse_args(list(argv) or [default_command])
    command = parsed.command

    if command == "overview":
        result = service.overview(parsed.days)
    elif command == "weekly":
        result = service.weekly()
    elif command == "monthly":
        result = service.monthly()
    elif command == "trends":
        result = service.trends()
    elif command == "summary":
        result = service.summary()
    elif command == "syllabus":
        print(service.syllabus()["syllabus_text"])
        return
    elif command == "report":
        report = service.report_text()
        print(report)
        report_file = _write_report(report)
        print(f"\n报告已保存至: {report_file}")
        return
    elif command == "plan":
        from study_trace.plan_progress import format_plan_summary

        result = service.plan()
        print(format_plan_summary(result))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    elif command == "plan-check":
        result = service.plan_check(source_dir=parsed.source_dir)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if not result["ok"]:
            raise SystemExit(1)
        return
    elif command == "plan-export":
        markdown = service.plan_export_text()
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
        csv_text = record_service.export_csv_text()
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
    """启动每日 Dashboard，并记录未处理异常。"""
    try:
        from study_trace.dashboard import Dashboard

        result = Dashboard().show()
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
    """分派顶层命令；空参数时启动本机 Web 应用。"""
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
            raise SystemExit("desktop 不接受额外参数")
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
    if command == "daily-plan":
        _cmd_daily_plan(args[1:])
        return
    if command == "timer":
        _cmd_timer(args[1:])
        return
    if command == "closeout":
        _cmd_closeout(args[1:])
        return
    if command == "verify":
        _cmd_verify(args[1:])
        return
    if command == "review":
        _cmd_review(args[1:])
        return
    if command == "migrate-legacy":
        _cmd_migrate_legacy()
        return
    if command == "analyze":
        _run_analysis_cli(args[1:], default_command=analyze_default)
        return
    _run_analysis_cli(args, default_command="overview")


if __name__ == "__main__":
    main()
