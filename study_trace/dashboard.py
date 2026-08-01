"""Daily phase-2 dashboard: deterministic task, timer and confirmed closeout."""

from __future__ import annotations

import datetime as dt
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from study_trace import closeout, session_timer
from study_trace.application import closeout as closeout_service
from study_trace.application import daily as daily_service
from study_trace.application import local_actions
from study_trace.application import timer as timer_service
from study_trace.daily_plan import DailyPlanError


FONT = "Microsoft YaHei UI"


def format_elapsed(seconds: float | int | None) -> str:
    value = max(0, int(float(seconds or 0)))
    return f"{value // 3600:02d}:{value % 3600 // 60:02d}:{value % 60:02d}"


def stop_boundary_reached(stop_at: str | None, now: dt.datetime | None = None) -> bool:
    if not stop_at:
        return False
    try:
        hour, minute = (int(part) for part in stop_at.split(":", 1))
        boundary = dt.time(hour, minute)
    except (TypeError, ValueError):
        return False
    return (now or dt.datetime.now().astimezone()).time().replace(second=0, microsecond=0) >= boundary


def format_weekly_checkpoint_progress(progress: dict) -> str:
    counts = progress.get("counts") if isinstance(progress.get("counts"), dict) else {}
    return (
        f"本周检查点 {int(progress.get('done') or 0)}/"
        f"{int(progress.get('minimum_done') or 0)}-{int(progress.get('maximum_done') or 0)}"
        f" · partial {int(counts.get('partial') or 0)}"
        f" · deferred {int(counts.get('deferred') or 0)}"
        f" · blocked {int(counts.get('blocked') or 0)}"
    )


def format_next_review(queue: list[dict]) -> str:
    if not queue:
        return "当前无到期复习"
    item = queue[0]
    identity = item.get("checkpoint_id") or (
        f"{item.get('task_id', '-')} / {item.get('dimension')}"
        if item.get("dimension")
        else item.get("action_id", "-")
    )
    if item.get("kind") == "reinforcement":
        return f"待强化 {identity} · 第 {item.get('interval_days', '-')} 天"
    return f"待复习 {identity} · 第 {item.get('interval_days', '-')} 天"


def format_action_status(card: dict) -> str:
    """Format the normalized action states for the compatibility dashboard."""
    labels = {
        "passed": "已通过",
        "not_passed": "未通过",
        "independent": "独立",
        "supported": "有支持",
        "unverified": "未验证",
        "due": "到期",
        "reinforcement": "强化",
        "none": "无",
    }

    def label(key: str) -> str:
        return labels.get(str(card.get(key) or "none"), "未确认")

    return (
        f"当前动作 · 理论 {label('theory_state')} · "
        f"实践 {label('practice_state')} · 复习 {label('review_state')}"
    )


class Dashboard:
    """The single daily entry point for phase-2 execution."""

    def __init__(self) -> None:
        self.root: tk.Tk | None = None
        self.plan: dict | None = None
        self.card: dict | None = None
        self.draft: dict | None = None
        self.draft_path: str | None = None
        self.joplin_note_id: str | None = None
        self.result: dict | None = None
        self._stop_alerted_session: str | None = None

    def show(self) -> dict | None:
        self.root = tk.Tk()
        self.root.title("study_trace - 阶段二每日执行")
        self.root.geometry("1080x760")
        self.root.minsize(900, 650)
        self.root.protocol("WM_DELETE_WINDOW", self.root.destroy)
        self._configure_style()
        self._build()
        self.refresh_plan()
        self._refresh_timer()
        self.root.mainloop()
        return self.result

    def _configure_style(self) -> None:
        assert self.root is not None
        style = ttk.Style(self.root)
        style.configure("Title.TLabel", font=(FONT, 18, "bold"))
        style.configure("Heading.TLabel", font=(FONT, 11, "bold"))
        style.configure("Muted.TLabel", foreground="#5b6470", font=(FONT, 9))
        style.configure("Timer.TLabel", font=("Consolas", 26, "bold"), foreground="#176b45")
        style.configure("TButton", padding=(10, 6), font=(FONT, 9))

    def _build(self) -> None:
        assert self.root is not None
        root = self.root
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)

        header = ttk.Frame(root, padding=(18, 14, 18, 10))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(1, weight=1)
        ttk.Label(header, text="阶段二每日执行", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        self.weekly_progress = tk.StringVar(value="当前动作状态")
        ttk.Label(
            header,
            textvariable=self.weekly_progress,
            style="Muted.TLabel",
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(3, 0))
        self.review_queue = tk.StringVar(value="当前无到期复习")
        ttk.Label(
            header,
            textvariable=self.review_queue,
            style="Muted.TLabel",
        ).grid(row=2, column=0, columnspan=2, sticky="w", pady=(2, 0))

        controls = ttk.Frame(header)
        controls.grid(row=0, column=1, sticky="e")
        ttk.Label(controls, text="精力").grid(row=0, column=0, padx=(0, 5))
        self.readiness = tk.StringVar(value="normal")
        ttk.Combobox(
            controls, textvariable=self.readiness, values=("low", "normal", "high"),
            state="readonly", width=8,
        ).grid(row=0, column=1, padx=(0, 12))
        ttk.Label(controls, text="最晚收尾").grid(row=0, column=2, padx=(0, 5))
        self.stop_at = tk.StringVar()
        ttk.Entry(controls, textvariable=self.stop_at, width=7).grid(row=0, column=3, padx=(0, 12))
        ttk.Label(controls, text="轨道").grid(row=0, column=4, padx=(0, 5))
        self.track = tk.StringVar(value="required")
        ttk.Combobox(
            controls, textvariable=self.track, values=("required", "enhancement"),
            state="readonly", width=12,
        ).grid(row=0, column=5, padx=(0, 10))
        ttk.Button(controls, text="刷新", command=self.refresh_plan).grid(row=0, column=6)

        body = ttk.Panedwindow(root, orient="horizontal")
        body.grid(row=1, column=0, sticky="nsew", padx=18, pady=(0, 16))

        left = ttk.Frame(body, padding=(0, 0, 12, 0))
        right = ttk.Frame(body, padding=(12, 0, 0, 0))
        body.add(left, weight=5)
        body.add(right, weight=4)
        left.columnconfigure(0, weight=1)
        left.rowconfigure(3, weight=1)
        right.columnconfigure(0, weight=1)
        right.rowconfigure(2, weight=1)

        self.task_title = ttk.Label(left, text="正在读取任务...", style="Heading.TLabel", wraplength=520)
        self.task_title.grid(row=0, column=0, sticky="ew", pady=(4, 6))
        self.task_meta = ttk.Label(left, text="", style="Muted.TLabel", wraplength=520)
        self.task_meta.grid(row=1, column=0, sticky="ew", pady=(0, 10))

        task_actions = ttk.Frame(left)
        task_actions.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        self.theory_button = ttk.Button(task_actions, text="打开理论", command=self.open_theory)
        self.theory_button.pack(side="left", padx=(0, 8))
        self.workdir_button = ttk.Button(task_actions, text="打开工作目录", command=self.open_workdir)
        self.workdir_button.pack(side="left", padx=(0, 8))
        self.joplin_button = ttk.Button(task_actions, text="打开 Joplin 笔记", command=self.open_joplin)
        self.joplin_button.pack(side="left")

        self.task_text = tk.Text(
            left, wrap="word", font=(FONT, 10), relief="solid", borderwidth=1,
            padx=12, pady=10, background="#fbfcfd",
        )
        self.task_text.grid(row=3, column=0, sticky="nsew")
        self.task_text.configure(state="disabled")

        timer_frame = ttk.Frame(right)
        timer_frame.grid(row=0, column=0, sticky="ew", pady=(4, 14))
        timer_frame.columnconfigure(0, weight=1)
        ttk.Label(timer_frame, text="本次专注计时", style="Heading.TLabel").grid(row=0, column=0, sticky="w")
        self.timer_label = ttk.Label(timer_frame, text="00:00:00", style="Timer.TLabel")
        self.timer_label.grid(row=1, column=0, sticky="w", pady=(4, 2))
        self.timer_meta = ttk.Label(timer_frame, text="未启动", style="Muted.TLabel", wraplength=420)
        self.timer_meta.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        timer_actions = ttk.Frame(timer_frame)
        timer_actions.grid(row=3, column=0, sticky="w")
        self.start_button = ttk.Button(timer_actions, text="启动", command=self.start_timer)
        self.start_button.pack(side="left", padx=(0, 6))
        self.pause_button = ttk.Button(timer_actions, text="暂停", command=self.pause_timer)
        self.pause_button.pack(side="left", padx=(0, 6))
        self.resume_button = ttk.Button(timer_actions, text="继续", command=self.resume_timer)
        self.resume_button.pack(side="left", padx=(0, 6))
        self.stop_button = ttk.Button(timer_actions, text="结束", command=self.stop_timer)
        self.stop_button.pack(side="left")

        closeout_header = ttk.Frame(right)
        closeout_header.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        closeout_header.columnconfigure(0, weight=1)
        ttk.Label(closeout_header, text="当前动作收尾", style="Heading.TLabel").grid(row=0, column=0, sticky="w")
        self.prepare_button = ttk.Button(closeout_header, text="生成收尾草稿", command=self.prepare_closeout)
        self.prepare_button.grid(row=0, column=1, sticky="e")

        form_canvas = tk.Canvas(right, highlightthickness=0)
        form_scroll = ttk.Scrollbar(right, orient="vertical", command=form_canvas.yview)
        form = ttk.Frame(form_canvas)
        form.bind("<Configure>", lambda _event: form_canvas.configure(scrollregion=form_canvas.bbox("all")))
        form_window = form_canvas.create_window((0, 0), window=form, anchor="nw")
        form_canvas.bind("<Configure>", lambda event: form_canvas.itemconfigure(form_window, width=event.width))
        form_canvas.configure(yscrollcommand=form_scroll.set)
        form_canvas.grid(row=2, column=0, sticky="nsew")
        form_scroll.grid(row=2, column=1, sticky="ns")
        form.columnconfigure(1, weight=1)

        self.questions_var = tk.StringVar(value="结束计时后生成草稿，系统会列出仍需你确认的事实。")
        ttk.Label(form, textvariable=self.questions_var, style="Muted.TLabel", wraplength=410).grid(
            row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10)
        )
        ttk.Label(form, text="结果").grid(row=1, column=0, sticky="nw", padx=(0, 8), pady=4)
        self.outcome = tk.StringVar(value="partial")
        ttk.Combobox(
            form, textvariable=self.outcome, values=("done", "partial", "deferred", "blocked"),
            state="readonly",
        ).grid(row=1, column=1, sticky="ew", pady=4)
        ttk.Label(form, text="实际完成").grid(row=2, column=0, sticky="nw", padx=(0, 8), pady=4)
        self.summary_text = tk.Text(form, height=4, wrap="word", font=(FONT, 9))
        self.summary_text.grid(row=2, column=1, sticky="ew", pady=4)
        ttk.Label(form, text="阻塞").grid(row=3, column=0, sticky="w", padx=(0, 8), pady=4)
        self.blocker = tk.StringVar()
        ttk.Entry(form, textvariable=self.blocker).grid(row=3, column=1, sticky="ew", pady=4)
        ttk.Label(form, text="下一检查点").grid(row=4, column=0, sticky="w", padx=(0, 8), pady=4)
        self.next_checkpoint = tk.StringVar()
        ttk.Entry(form, textvariable=self.next_checkpoint).grid(row=4, column=1, sticky="ew", pady=4)
        ttk.Label(form, text="完成方式").grid(row=5, column=0, sticky="w", padx=(0, 8), pady=4)
        self.support_level = tk.StringVar()
        ttk.Combobox(
            form, textvariable=self.support_level,
            values=("独立", "查文档", "与 AI 协作"), state="readonly",
        ).grid(row=5, column=1, sticky="ew", pady=4)
        self.theory_gate = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            form, text="理论题或闭卷口述已经纠正并通过", variable=self.theory_gate
        ).grid(row=6, column=0, columnspan=2, sticky="w", pady=(8, 4))
        ttk.Label(form, text="证据文件\n(每行一个)").grid(row=7, column=0, sticky="nw", padx=(0, 8), pady=4)
        self.evidence_text = tk.Text(form, height=4, wrap="none", font=("Consolas", 8))
        self.evidence_text.grid(row=7, column=1, sticky="ew", pady=4)
        self.save_button = ttk.Button(form, text="确认并保存", command=self.save_closeout, state="disabled")
        self.save_button.grid(row=8, column=0, columnspan=2, sticky="ew", pady=(12, 4))

    def refresh_plan(self) -> None:
        previous_task_id = self.card.get("id") if self.card else None
        try:
            self.plan = daily_service.get_daily_plan(
                readiness=self.readiness.get(),
                stop_at=self.stop_at.get().strip() or None,
                track=self.track.get(),
            )
        except (DailyPlanError, ValueError) as error:
            messagebox.showerror("执行卡读取失败", str(error))
            return
        if self.plan["state"] != "ready":
            self.card = None
            self.joplin_note_id = None
            self.weekly_progress.set("当前没有可执行动作")
            self.review_queue.set(format_next_review(self.plan.get("review_queue", [])))
            self.task_title.configure(text=self.plan.get("message", "当前没有任务"))
            self.task_meta.configure(text="")
            self._set_task_text("")
            return
        self.card = self.plan["cards"][0]
        self.weekly_progress.set(format_action_status(self.card))
        self.review_queue.set(format_next_review(self.plan.get("review_queue", [])))
        self.prepare_button.configure(
            state="normal" if self.card.get("kind") == "task" else "disabled"
        )
        if self.card.get("id") != previous_task_id:
            self.joplin_note_id = None
        self.task_title.configure(text=f"[{self.card['id']}] {self.card['title']}")
        checkpoint = self.card.get("current_checkpoint")
        if isinstance(checkpoint, dict):
            self.task_meta.configure(
                text=(
                    f"{self.card['track']} · {self.card['mode']} · 检查点 "
                    f"{self.card['checkpoint_position']}/{self.card['checkpoint_count']} · "
                    f"{checkpoint['id']}"
                )
            )
            lines = ["现在只做", checkpoint["title"]]
        else:
            self.task_meta.configure(
                text=(
                    f"{self.card.get('kind', 'task')} · "
                    f"{self.card.get('action_id', '-')} · {format_action_status(self.card)}"
                )
            )
            lines = ["现在只做", self.card.get("current_action") or self.card["title"]]
            focus = self.card.get("focus_step") or {}
            if focus:
                lines.extend(["", "动作来源", f"{focus.get('id', '-')} · {focus.get('title', '')}"])
            lines.extend(["", "状态", format_action_status(self.card)])
        lines.extend([
            "",
            "目标",
            self.card["goal"],
            "",
            "当日弹性",
            self.plan["flex_guidance"],
            "",
            "理论入口",
        ])
        for topic in self.card.get("theory", []):
            sections = "；".join(topic.get("sections") or []) or "按任务目标查阅"
            lines.append(f"- {topic['title']}：{sections}（练习已答 {topic['answered_exercises']}）")
        lines.extend(["", "产物与证据"])
        lines.extend(f"- {item}" for item in self.card.get("outputs", []))
        lines.extend(["", "闭环条件"])
        lines.extend(f"- {item}" for item in self.card.get("done", []))
        lines.append("- 理论、实践、非空证据文件和确认记录缺一不可")
        if self.card.get("entry_policy") == "quick-revalidation-v1":
            lines.extend(["", "T0 快速复验：先运行旧成果；只有失败才回到完整重学。"])
        self._set_task_text("\n".join(lines))

    def _set_task_text(self, value: str) -> None:
        self.task_text.configure(state="normal")
        self.task_text.delete("1.0", "end")
        self.task_text.insert("1.0", value)
        self.task_text.configure(state="disabled")

    def open_theory(self) -> None:
        if not self.card:
            return
        topic_ids = [
            str(topic.get("topic_id"))
            for topic in self.card.get("theory", [])
            if topic.get("topic_id")
        ]
        if not topic_ids:
            messagebox.showinfo("理论入口", "当前任务没有映射到可打开的理论主题。")
            return
        try:
            for topic_id in topic_ids:
                local_actions.open_theory(topic_id)
        except local_actions.LocalActionError as error:
            messagebox.showwarning("理论入口", str(error))

    def open_workdir(self) -> None:
        if not self.card:
            return
        try:
            local_actions.open_workspace()
        except local_actions.LocalActionError as error:
            messagebox.showwarning("工作目录", str(error))

    def open_joplin(self) -> None:
        if not self.card:
            return
        try:
            local_actions.open_joplin()
        except local_actions.LocalActionError as error:
            messagebox.showwarning("Joplin 不可用", str(error))

    def _refresh_timer(self) -> None:
        if not self.root or not self.root.winfo_exists():
            return
        try:
            timer = timer_service.get_timer_status()
            state = timer.get("state", "idle")
            self.timer_label.configure(text=format_elapsed(timer.get("elapsed_seconds")))
            self.timer_meta.configure(
                text=(
                    f"{state} · {timer.get('task_id', '-')} / "
                    f"{timer.get('action_id') or timer.get('checkpoint_id') or '-'}"
                    + (f" · 最晚 {timer['stop_at']}" if timer.get("stop_at") else "")
                )
            )
            self.start_button.configure(state="normal" if state == "idle" and self.card else "disabled")
            self.pause_button.configure(state="normal" if state == "running" else "disabled")
            self.resume_button.configure(state="normal" if state == "paused" else "disabled")
            self.stop_button.configure(state="normal" if state in {"running", "paused"} else "disabled")
            if (
                state == "running"
                and stop_boundary_reached(timer.get("stop_at"))
                and self._stop_alerted_session != timer.get("session_id")
            ):
                self._stop_alerted_session = timer.get("session_id")
                messagebox.showinfo(
                    "到达收尾时间",
                    "已到设定的最晚收尾时间。计时不会被强制截断；请结束计时并保存当前事实。",
                )
        except session_timer.TimerError as error:
            self.timer_meta.configure(text=str(error))
        self.root.after(1000, self._refresh_timer)

    def start_timer(self) -> None:
        if not self.card:
            return
        try:
            checkpoint = self.card.get("current_checkpoint") or {}
            arguments = {
                "stop_at": self.stop_at.get().strip() or None,
                "task_override": self.card["id"],
            }
            if checkpoint.get("id"):
                arguments["expected_checkpoint"] = checkpoint["id"]
            if self.card.get("action_id"):
                arguments["expected_action"] = self.card["action_id"]
            timer_service.start_current_timer(
                **arguments,
            )
        except session_timer.TimerError as error:
            messagebox.showwarning("无法启动计时", str(error))

    def pause_timer(self) -> None:
        self._timer_action(timer_service.pause_timer)

    def resume_timer(self) -> None:
        self._timer_action(timer_service.resume_timer)

    def stop_timer(self) -> None:
        self._timer_action(timer_service.stop_timer)

    @staticmethod
    def _timer_action(action) -> None:
        try:
            action()
        except session_timer.TimerError as error:
            messagebox.showwarning("计时器", str(error))

    def prepare_closeout(self) -> None:
        if not self.card or not self.root:
            return
        if self.card.get("kind") in {"review", "reinforcement"}:
            messagebox.showinfo("当前动作", "复习动作请在计划与复习页确认。")
            return
        self.prepare_button.configure(state="disabled", text="正在生成...")
        task_id = self.card["id"]
        track = self.track.get()

        def work() -> None:
            try:
                prepared = closeout_service.prepare_cli_closeout(
                    use_ai=True,
                    task_override=task_id,
                    track=track,
                )
                self.draft_path = str(prepared["draft_path"])
                self.root.after(0, lambda: self._apply_draft(prepared["draft"]))
            except Exception as error:
                self.root.after(0, lambda error=error: self._prepare_failed(error))

        threading.Thread(target=work, daemon=True).start()

    def _prepare_failed(self, error: Exception) -> None:
        self.prepare_button.configure(state="normal", text="生成收尾草稿")
        messagebox.showerror("收尾草稿生成失败", str(error))

    def _apply_draft(self, draft: dict) -> None:
        self.draft = draft
        self.prepare_button.configure(state="normal", text="重新生成草稿")
        self.outcome.set(str(draft.get("outcome") or "partial"))
        self.summary_text.delete("1.0", "end")
        self.summary_text.insert("1.0", str(draft.get("outcome_summary") or ""))
        self.blocker.set(str(draft.get("blocker") or ""))
        self.next_checkpoint.set(str(draft.get("next_checkpoint") or ""))
        self.support_level.set(str(draft.get("support_level") or ""))
        self.theory_gate.set(draft.get("theory_gate_passed") is True)
        self.evidence_text.delete("1.0", "end")
        self.evidence_text.insert("1.0", "\n".join(draft.get("evidence") or []))
        questions = draft.get("questions") or []
        warnings = draft.get("warnings") or []
        self.questions_var.set("\n".join([*(f"需要确认：{item}" for item in questions), *warnings]))
        self.save_button.configure(state="normal")

    def save_closeout(self) -> None:
        if not self.draft or not self.card or not self.draft_path:
            return
        draft = dict(self.draft)
        draft.update(
            {
                "outcome": self.outcome.get(),
                "outcome_summary": self.summary_text.get("1.0", "end").strip(),
                "blocker": self.blocker.get().strip(),
                "next_checkpoint": self.next_checkpoint.get().strip(),
                "support_level": self.support_level.get() or None,
                "theory_gate_passed": self.theory_gate.get(),
                "evidence": [
                    line.strip()
                    for line in self.evidence_text.get("1.0", "end").splitlines()
                    if line.strip()
                ],
            }
        )
        prompt = (
            f"任务：{draft['task_id']}\n检查点：{draft['checkpoint_id']}\n"
            f"结果：{draft['outcome']}\n\n确认后会写入学习记录；完成态必须满足全部闭环条件。"
        )
        if not messagebox.askyesno("确认保存", prompt):
            return
        try:
            receipt = closeout_service.confirm_cli_closeout(
                self.draft_path,
                draft,
                confirmed=True,
            )
        except closeout.CloseoutError as error:
            messagebox.showerror("不能保存", str(error))
            return
        record = receipt["record"]
        self.joplin_note_id = receipt["joplin"].get("note_id")
        note_warning = ""
        if receipt["joplin"]["state"] in {"unavailable", "failed"}:
            note_warning = f"\nJoplin 未追加：{receipt['joplin'].get('error') or '未知错误'}"
        self.result = record
        self.draft = None
        self.draft_path = None
        self.save_button.configure(state="disabled")
        self.refresh_plan()
        messagebox.showinfo("已保存", f"检查点记录已写入。{note_warning}")
