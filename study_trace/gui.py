"""
study_trace.gui - Tkinter 问卷表单
"""


from __future__ import annotations
import math
import os
import traceback
import tkinter as tk
from tkinter import ttk, messagebox
import re
import uuid
from . import storage
from .syllabus import get_exercise_stats, get_today_assistant_time


# ── 单实例锁 ──────────────────────────────────────────

def _get_lock_file():
    """返回当前运行时数据根目录对应的 GUI 单实例锁。"""
    return storage.get_data_dir().parent / ".reasonix" / "gui.lock"

# 尝试导入 Windows API（非 Windows 上不可用）
try:
    import ctypes
    from ctypes import wintypes
    _kernel32 = ctypes.windll.kernel32
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _HAS_WIN32_API = True
except (ImportError, AttributeError):
    _kernel32 = None
    _HAS_WIN32_API = False


def _acquire_lock() -> bool:
    """尝试获取单实例锁，成功返回 True"""
    lock_file = _get_lock_file()
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    if lock_file.exists():
        try:
            pid = int(lock_file.read_text(encoding="utf-8").strip())
            if _HAS_WIN32_API:
                handle = _kernel32.OpenProcess(0x0400, False, pid)  # PROCESS_QUERY_INFORMATION
                if handle:
                    _kernel32.CloseHandle(handle)
                    return False  # 已有实例运行
                # 进程已死，锁过期
            else:
                # 非 Windows：用 os.kill 检查进程
                try:
                    os.kill(pid, 0)
                    return False  # 进程还在
                except (OSError, PermissionError):
                    pass  # 进程已死
        except (ValueError, OSError, TypeError):
            pass
        # 锁过期，删除旧锁
        try:
            lock_file.unlink()
        except OSError:
            pass
    lock_file.write_text(str(os.getpid()), encoding="utf-8")
    return True


def _release_lock():
    """释放单实例锁"""
    lock_file = _get_lock_file()
    try:
        if lock_file.exists():
            # 只删除自己的锁（检查 PID 一致）
            pid = int(lock_file.read_text(encoding="utf-8").strip())
            if pid == os.getpid():
                lock_file.unlink()
    except (OSError, ValueError):
        pass


# 字体：直接指定，Tkinter 在字体缺失时会自动回退到默认字体
_FONT_FAMILY = "Microsoft YaHei UI"
_LOCK_HELD = False  # 跟踪锁状态


def _font(size: int, bold: bool = False) -> tuple:
    weight = "bold" if bold else "normal"
    return (_FONT_FAMILY, size, weight)


class _Cancelled:
    """表示用户取消的哨兵值，与 None（锁占用）区分"""
    pass


CANCELLED = _Cancelled()


HOURS_PER_STUDY_BLOCK = 1.5
BLOCK_HOUR_TOLERANCE = 1.0


def expected_block_hours(blocks: list[int]) -> float:
    """返回已选学习块对应的近似学习时长。"""
    return len(blocks) * HOURS_PER_STUDY_BLOCK


def has_block_hour_mismatch(blocks: list[int], duration_hours: float | int | None) -> bool:
    """判断用户填写时长与所选学习块是否相差超过容许范围。"""
    if not blocks or isinstance(duration_hours, bool) or not isinstance(duration_hours, (int, float)):
        return False
    if not math.isfinite(float(duration_hours)) or duration_hours <= 0:
        return False
    return abs(float(duration_hours) - expected_block_hours(blocks)) > BLOCK_HOUR_TOLERANCE


class StudyForm:
    """每日学习情况问卷表单"""

    def __init__(self):
        self.result = None
        self._submitting = False

    def _center_window(self, width: int, height: int):
        """将窗口居中显示"""
        self.root.update_idletasks()
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 2)
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    def show(self) -> dict | None:
        global _LOCK_HELD
        # 单实例检查
        if not _acquire_lock():
            messagebox.showwarning("学习教练", "程序已在运行中。\n请检查系统托盘或任务栏。")
            return None

        _LOCK_HELD = True
        self.result = CANCELLED

        self.root = tk.Tk()
        self.root.title("学习教练 - 每日检查")
        self.root.attributes("-topmost", True)

        # ── 可滚动区域 ──
        self.canvas = tk.Canvas(self.root, width=540, highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self.root, orient="vertical", command=self.canvas.yview)
        self.scroll_frame = ttk.Frame(self.canvas)

        self.scroll_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )

        self._canvas_window = self.canvas.create_window(
            (0, 0), window=self.scroll_frame, anchor="nw"
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        # 鼠标滚轮
        self._bind_mousewheel()

        # Canvas 宽度跟随窗口
        self.root.bind("<Configure>", self._on_root_configure)

        self._build_widgets()

        # 窗口尺寸：宽度 540 + 滚动条，高度最大为屏幕高度-100
        self.root.update_idletasks()
        screen_h = self.root.winfo_screenheight()
        content_h = self.scroll_frame.winfo_reqheight()
        visible_h = min(content_h + 30, screen_h - 80)
        self._center_window(540 + 20, visible_h)

        # 键盘快捷键
        self.root.bind("<Return>", lambda e: self._on_submit())
        self.root.bind("<Escape>", lambda e: self._on_close())

        # 点 X 时弹确认
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.root.mainloop()

        if _LOCK_HELD:
            _release_lock()
            _LOCK_HELD = False

        if isinstance(self.result, _Cancelled):
            return None
        return self.result

    def _bind_mousewheel(self):
        """绑定鼠标滚轮到 Canvas 滚动"""
        def _on_mousewheel(event):
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        # Windows
        self.canvas.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", _on_mousewheel))
        self.canvas.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))
        # Linux (备用)
        self.canvas.bind("<Enter>", lambda e: self.canvas.bind_all("<Button-4>",
            lambda ev: self.canvas.yview_scroll(-1, "units")), add="+")
        self.canvas.bind("<Enter>", lambda e: self.canvas.bind_all("<Button-5>",
            lambda ev: self.canvas.yview_scroll(1, "units")), add="+")

    def _on_root_configure(self, event):
        """窗口大小变化时同步 Canvas 内窗口宽度"""
        if hasattr(self, 'canvas') and self.canvas.winfo_exists():
            w = self.canvas.winfo_width()
            self.canvas.itemconfig(self._canvas_window, width=w)

    def _on_close(self):
        """关闭窗口前确认"""
        if messagebox.askyesno("确认", "确定要退出吗？未保存的数据将丢失。"):
            self.result = CANCELLED
            # 不在 close handler 里释放锁——交给 show() 的 finally 逻辑处理
            self.root.destroy()

    def _parse_duration(self, raw: str):
        """解析时长输入，支持 '2', '2.5', '2h', '2.5h' 等"""
        if not raw or not raw.strip():
            return None
        s = raw.strip()
        s = re.sub(r"[hH小时]+.*$", "", s).strip()
        try:
            val = float(s)
            if val <= 0:
                return None  # 负数和零不合法
            return val
        except ValueError:
            return None

    @staticmethod
    def _parse_int(raw: str) -> int | None:
        """解析整数字段，空或非法返回 None"""
        if not raw or not raw.strip():
            return None
        try:
            val = int(raw.strip())
            if val < 0:
                return None
            return val
        except ValueError:
            return None

    def _build_widgets(self):
        tk.Label(self.scroll_frame, text="\U0001f4da 今天的学习情况",
                 font=_font(14, bold=True)).pack(pady=(15, 5))

        # 类型选择
        self.study_type = tk.StringVar(value="study")
        frame_type = ttk.Frame(self.scroll_frame)
        frame_type.pack(pady=5)
        ttk.Label(frame_type, text="今天学习了吗？",
                  font=_font(11)).pack(side=tk.LEFT, padx=5)
        ttk.Radiobutton(frame_type, text="学习了", variable=self.study_type,
                        value="study", command=self._toggle_mode).pack(side=tk.LEFT, padx=5)
        ttk.Radiobutton(frame_type, text="休息日", variable=self.study_type,
                        value="rest", command=self._toggle_mode).pack(side=tk.LEFT, padx=5)

        # 学习模式
        self.study_frame = ttk.LabelFrame(self.scroll_frame, text="", padding=10)
        self.study_frame.pack(fill=tk.BOTH, padx=15, pady=5, expand=True)
        self._build_study_fields()

        # 休息模式
        self.rest_frame = ttk.LabelFrame(self.scroll_frame, text="", padding=10)
        self._build_rest_fields()

        self._toggle_mode()

        # 提交按钮
        btn_frame = ttk.Frame(self.scroll_frame)
        btn_frame.pack(pady=15)
        self.btn_submit = tk.Button(btn_frame, text="\u2705 提交",
                        font=_font(12, bold=True),
                        bg="#0078D7", fg="white",
                        command=self._on_submit,
                        padx=30, pady=5)
        self.btn_submit.pack()

    def _build_study_fields(self):
        row = 0
        ttk.Label(self.study_frame, text="学习时长（小时）：",
                  font=_font(11)).grid(row=row, column=0, sticky="w", pady=3)
        self.entry_duration = ttk.Entry(self.study_frame, width=10, font=_font(11))
        self.entry_duration.grid(row=row, column=1, sticky="w", pady=3)
        ttk.Label(self.study_frame, text="直接输数字，如 2 或 2.5",
                  font=_font(10), foreground="gray").grid(row=row, column=2, sticky="w", padx=5)
        row += 1

        ttk.Label(self.study_frame, text="完成的学习块：",
                  font=_font(11)).grid(row=row, column=0, columnspan=2, sticky="w", pady=3)
        row += 1
        self.block_vars = {}
        bf = ttk.Frame(self.study_frame)
        bf.grid(row=row, column=0, columnspan=2, sticky="w", pady=2)
        for i in sorted(storage.BLOCK_NAMES.keys()):
            name = storage.BLOCK_NAMES[i]
            v = tk.BooleanVar()
            ttk.Checkbutton(bf, text=name, variable=v).grid(row=(i-1)//3, column=(i-1)%3, sticky="w", padx=5, pady=2)
            self.block_vars[i] = v
        row += 1

        ttk.Label(self.study_frame, text="主要学了什么？",
                  font=_font(11)).grid(row=row, column=0, sticky="w", pady=3)
        self.entry_content = ttk.Entry(self.study_frame, width=50, font=_font(11))
        self.entry_content.grid(row=row, column=1, columnspan=2, sticky="ew", pady=3, padx=5)
        row += 1

        # 所属计划/课程（多课程隔离）
        self.plan_var = tk.StringVar(value="")
        self._plan_name_to_id = {}
        try:
            from study_trace.syllabus import load_all_plans
            _plans = load_all_plans()
            if _plans:
                plan_options = [""] + [p["name"] for p in _plans]
                self.plan_var = tk.StringVar(value="")
                ttk.Label(self.study_frame, text="所属课程：",
                          font=_font(11)).grid(row=row, column=0, sticky="w", pady=3)
                combo = ttk.Combobox(
                    self.study_frame, textvariable=self.plan_var,
                    values=plan_options, width=30, font=_font(11), state="readonly"
                )
                combo.grid(row=row, column=1, sticky="w", pady=3)
                ttk.Label(self.study_frame, text="可选，用于课程隔离分析",
                          font=_font(10), foreground="gray").grid(row=row, column=2, sticky="w", padx=5)
                self._plan_name_to_id = {p["name"]: p["id"] for p in _plans}
                row += 1
        except Exception:
            pass

        ttk.Label(self.study_frame, text="今天属于（可多选）：",
                  font=_font(11)).grid(row=row, column=0, sticky="w", pady=3)
        cf = ttk.Frame(self.study_frame)
        cf.grid(row=row, column=1, columnspan=2, sticky="w", pady=3, padx=5)
        self.category_vars = {}
        for i, opt in enumerate(storage.CATEGORY_OPTIONS):
            v = tk.BooleanVar()
            cb = ttk.Checkbutton(cf, text=opt, variable=v)
            cb.grid(row=0, column=i, sticky="w", padx=3)
            self.category_vars[opt] = v
        row += 1

        ttk.Label(self.study_frame, text="卡住的问题（没有写 无）：",
                  font=_font(11)).grid(row=row, column=0, sticky="w", pady=3)
        self.entry_stuck = ttk.Entry(self.study_frame, width=50, font=_font(11))
        self.entry_stuck.grid(row=row, column=1, columnspan=2, sticky="ew", pady=3, padx=5)
        self.entry_stuck.insert(0, "无")
        row += 1

        ttk.Label(self.study_frame, text="明天计划从哪里开始？",
                  font=_font(11)).grid(row=row, column=0, sticky="w", pady=3)
        self.entry_next = ttk.Entry(self.study_frame, width=50, font=_font(11))
        self.entry_next.grid(row=row, column=1, columnspan=2, sticky="ew", pady=3, padx=5)
        row += 1

        ttk.Label(self.study_frame, text="今天状态：",
                  font=_font(11)).grid(row=row, column=0, sticky="w", pady=3)
        self.status_var = tk.StringVar(value="一般")
        sf = ttk.Frame(self.study_frame)
        sf.grid(row=row, column=1, columnspan=2, sticky="w", pady=3, padx=5)
        for opt in storage.STATUS_OPTIONS:
            ttk.Radiobutton(sf, text=opt, variable=self.status_var, value=opt).pack(side=tk.LEFT, padx=3)
        row += 1

        # ── 扩展字段（v1 新增）────────────────────
        # 自评掌握度 — 改 Combobox 避免水平溢出
        ttk.Label(self.study_frame, text="掌握程度：",
                  font=_font(11)).grid(row=row, column=0, sticky="w", pady=3)
        self.mastery_var = tk.StringVar(value="")
        mastery_options = [""] + [f"{v} {storage.MASTERY_OPTIONS[v]}" for v in sorted(storage.MASTERY_OPTIONS.keys())]
        self.mastery_menu = ttk.Combobox(self.study_frame, textvariable=self.mastery_var,
                                         values=mastery_options, width=32, font=_font(11), state="readonly")
        self.mastery_menu.grid(row=row, column=1, columnspan=2, sticky="w", pady=3, padx=5)
        row += 1

        # 学习材料类型（多选）
        ttk.Label(self.study_frame, text="学习材料（可多选）：",
                  font=_font(11)).grid(row=row, column=0, sticky="w", pady=3)
        self.material_vars = {}
        mf = ttk.Frame(self.study_frame)
        mf.grid(row=row, column=1, columnspan=2, sticky="w", pady=2, padx=5)
        for i, opt in enumerate(storage.MATERIAL_OPTIONS):
            v = tk.BooleanVar()
            cb = ttk.Checkbutton(mf, text=opt, variable=v)
            cb.grid(row=i//4, column=i%4, sticky="w", padx=3, pady=1)
            self.material_vars[opt] = v
        row += 1

        # 学习动作（多选）
        ttk.Label(self.study_frame, text="学习动作（可多选）：",
                  font=_font(11)).grid(row=row, column=0, sticky="w", pady=3)
        self.action_vars = {}
        af = ttk.Frame(self.study_frame)
        af.grid(row=row, column=1, columnspan=2, sticky="w", pady=2, padx=5)
        for i, opt in enumerate(storage.ACTION_OPTIONS):
            v = tk.BooleanVar()
            cb = ttk.Checkbutton(af, text=opt, variable=v)
            cb.grid(row=i//4, column=i%4, sticky="w", padx=3, pady=1)
            self.action_vars[opt] = v
        row += 1

        # 睡眠时长
        ttk.Label(self.study_frame, text="昨晚睡眠（小时）：",
                  font=_font(11)).grid(row=row, column=0, sticky="w", pady=3)
        self.entry_sleep = ttk.Entry(self.study_frame, width=10, font=_font(11))
        self.entry_sleep.grid(row=row, column=1, sticky="w", pady=3)
        ttk.Label(self.study_frame, text="可选，如 7.5",
                  font=_font(10), foreground="gray").grid(row=row, column=2, sticky="w", padx=5)
        row += 1

        # 练习统计 — 自动从 study-assistant 读取
        self._exercise_stats = {}
        try:
            self._exercise_stats = get_exercise_stats()
        except Exception:
            pass
        ttk.Label(self.study_frame, text="练习统计：",
                  font=_font(11)).grid(row=row, column=0, sticky="w", pady=3)
        total = self._exercise_stats.get("total", 0)
        correct = self._exercise_stats.get("correct", 0)
        rate = self._exercise_stats.get("rate", 0.0)
        if total > 0:
            ex_label = f"共答 {total} 题，正确 {correct} 题（{rate}%）"
        else:
            ex_label = "暂无练习数据"
        self.lbl_exercise = ttk.Label(self.study_frame, text=ex_label,
                                      font=_font(11), foreground="#555")
        self.lbl_exercise.grid(row=row, column=1, columnspan=2, sticky="w", pady=3, padx=5)
        ttk.Label(self.study_frame, text="自动同步自 study-assistant",
                  font=_font(10), foreground="gray").grid(row=row, column=2, sticky="w", padx=5)
        row += 1

        # ── STATUS.md 同步字段 ─────────────────
        row += 1
        status_frame = ttk.LabelFrame(self.study_frame, text="📋 STATUS.md 同步", padding=8)
        status_frame.grid(row=row, column=0, columnspan=3, sticky="ew", pady=(8, 0), padx=0)
        status_frame.columnconfigure(1, weight=1)

        sr = 0

        # ── 今日计划（只读，来自 STATUS.md）──
        # 算法：
        #   1. 优先：系统日期对应条目（不管 Done 状态，这就是今天的计划）
        #   2. 次选：STATUS.md 中 Must 非空的最新条目
        #   3. 保底：STATUS.md 中最新的条目
        self._today_plan = {}
        self._today_plan_date = None
        try:
            from study_trace.status_md import parse_status_md, get_status_path
            import datetime as _dt

            _entries = parse_status_md(get_status_path())
            if _entries:
                _sorted_dates = sorted(_entries.keys())
                _sys_today = _dt.date.today().strftime("%Y-%m-%d")
                _sys_entry = _entries.get(_sys_today)

                if _sys_entry and _sys_entry.get("must", "").strip():
                    # 系统日期条目有 Must → 这就是今天的计划
                    self._today_plan = _sys_entry
                    self._today_plan_date = _sys_today
                else:
                    # 系统日期没有 Must → 找最新有 Must 的条目
                    _with_must = [d for d in reversed(_sorted_dates)
                                  if _entries[d].get("must", "").strip()]
                    if _with_must:
                        _best = _with_must[0]
                        self._today_plan = _entries[_best]
                        self._today_plan_date = _best
                    else:
                        self._today_plan = _entries[_sorted_dates[-1]]
                        self._today_plan_date = _sorted_dates[-1]
        except Exception:
            pass

        # 始终显示标题行（含日期），让用户知道匹配到了什么
        _plan_date_label = f" ({self._today_plan_date})" if self._today_plan_date else ""
        plan_header = ttk.Label(status_frame,
            text=f"📌 今日计划{_plan_date_label}（来自 STATUS.md，供对比）：",
            font=_font(10, bold=True), foreground="#555")
        plan_header.grid(row=sr, column=0, columnspan=3, sticky="w", pady=(0, 3))
        sr += 1

        if self._today_plan.get("must") or self._today_plan.get("should") or self._today_plan.get("could"):
            for field_key, label in [("must", "Must"), ("should", "Should"), ("could", "Could")]:
                val = self._today_plan.get(field_key, "")
                if val:
                    # 截断过长文本
                    display = val[:100] + "…" if len(val) > 100 else val
                    lbl = ttk.Label(status_frame, text=f"  {label}：{display}",
                                    font=_font(9), foreground="#888", wraplength=400, justify="left")
                    lbl.grid(row=sr, column=0, columnspan=3, sticky="w", pady=1)
                    sr += 1
        else:
            ttk.Label(status_frame, text="  （STATUS.md 中该日期无计划内容）",
                      font=_font(9), foreground="#aaa").grid(
                row=sr, column=0, columnspan=3, sticky="w", pady=1)
            sr += 1
        sr += 1  # 空行

        # ── 今日收尾（Done/Green/Blocked/Next）──
        ttk.Label(status_frame, text="📝 今日收尾（写入今天 STATUS 条目）：",
                  font=_font(10, bold=True), foreground="#333").grid(
            row=sr, column=0, columnspan=3, sticky="w", pady=(0, 3))
        sr += 1

        ttk.Label(status_frame, text="Done：", font=_font(10)).grid(row=sr, column=0, sticky="w", pady=2)
        self.entry_status_done = ttk.Entry(status_frame, width=45, font=_font(10))
        self.entry_status_done.grid(row=sr, column=1, sticky="ew", pady=2, padx=5)
        ttk.Label(status_frame, text="← 自动填学习内容，可修改",
                  font=_font(9), foreground="gray").grid(row=sr, column=2, sticky="w", padx=5)
        sr += 1

        ttk.Label(status_frame, text="Green：", font=_font(10)).grid(row=sr, column=0, sticky="w", pady=2)
        self.entry_status_green = ttk.Entry(status_frame, width=45, font=_font(10))
        self.entry_status_green.grid(row=sr, column=1, sticky="ew", pady=2, padx=5)
        ttk.Label(status_frame, text="最后可运行 commit / 测试",
                  font=_font(9), foreground="gray").grid(row=sr, column=2, sticky="w", padx=5)
        sr += 1

        ttk.Label(status_frame, text="Blocked：", font=_font(10)).grid(row=sr, column=0, sticky="w", pady=2)
        self.entry_status_blocked = ttk.Entry(status_frame, width=45, font=_font(10))
        self.entry_status_blocked.grid(row=sr, column=1, sticky="ew", pady=2, padx=5)
        ttk.Label(status_frame, text="← 自动填卡点，可修改",
                  font=_font(9), foreground="gray").grid(row=sr, column=2, sticky="w", padx=5)
        sr += 1

        ttk.Label(status_frame, text="Next：", font=_font(10)).grid(row=sr, column=0, sticky="w", pady=2)
        self.entry_status_next = ttk.Entry(status_frame, width=45, font=_font(10))
        self.entry_status_next.grid(row=sr, column=1, sticky="ew", pady=2, padx=5)
        ttk.Label(status_frame, text="← 自动填明天起点，可修改",
                  font=_font(9), foreground="gray").grid(row=sr, column=2, sticky="w", padx=5)
        sr += 1
        sr += 1  # 空行

        # ── 明日规划（Must/Should/Could）──
        ttk.Label(status_frame, text="📅 明日规划（写入明天 STATUS 条目）：",
                  font=_font(10, bold=True), foreground="#333").grid(
            row=sr, column=0, columnspan=3, sticky="w", pady=(0, 3))
        sr += 1

        ttk.Label(status_frame, text="Must：", font=_font(10)).grid(row=sr, column=0, sticky="w", pady=2)
        self.entry_status_must = ttk.Entry(status_frame, width=45, font=_font(10))
        self.entry_status_must.grid(row=sr, column=1, sticky="ew", pady=2, padx=5)
        ttk.Label(status_frame, text="唯一必须完成的可验证结果",
                  font=_font(9), foreground="gray").grid(row=sr, column=2, sticky="w", padx=5)
        sr += 1

        ttk.Label(status_frame, text="Should：", font=_font(10)).grid(row=sr, column=0, sticky="w", pady=2)
        self.entry_status_should = ttk.Entry(status_frame, width=45, font=_font(10))
        self.entry_status_should.grid(row=sr, column=1, sticky="ew", pady=2, padx=5)
        ttk.Label(status_frame, text="完成 Must 之后再做",
                  font=_font(9), foreground="gray").grid(row=sr, column=2, sticky="w", padx=5)
        sr += 1

        ttk.Label(status_frame, text="Could：", font=_font(10)).grid(row=sr, column=0, sticky="w", pady=2)
        self.entry_status_could = ttk.Entry(status_frame, width=45, font=_font(10))
        self.entry_status_could.grid(row=sr, column=1, sticky="ew", pady=2, padx=5)
        ttk.Label(status_frame, text="有余力才做，不做不欠账",
                  font=_font(9), foreground="gray").grid(row=sr, column=2, sticky="w", padx=5)

        row += 1

        # ── 低负担估时校准字段 ────────────────────
        ttk.Label(self.study_frame, text="v7 任务引用：",
                  font=_font(11)).grid(row=row, column=0, sticky="w", pady=3)
        self.entry_v7_task_ref = ttk.Entry(self.study_frame, width=30, font=_font(11))
        self.entry_v7_task_ref.grid(row=row, column=1, sticky="w", pady=3, padx=5)
        ttk.Label(self.study_frame, text="如 phase-2/wk-05",
                  font=_font(9), foreground="gray").grid(row=row, column=2, sticky="w", padx=5)
        row += 1

        ttk.Label(self.study_frame, text="预估用时（分钟）：",
                  font=_font(11)).grid(row=row, column=0, sticky="w", pady=3)
        self.entry_estimate = ttk.Entry(self.study_frame, width=10, font=_font(11))
        self.entry_estimate.grid(row=row, column=1, sticky="w", pady=3, padx=5)
        ttk.Label(self.study_frame, text="填写预估，后续对比实际",
                  font=_font(9), foreground="gray").grid(row=row, column=2, sticky="w", padx=5)
        row += 1

        ttk.Label(self.study_frame, text="Must 结果：",
                  font=_font(11)).grid(row=row, column=0, sticky="w", pady=3)
        self.must_status_var = tk.StringVar(value="")
        must_status_opts = ["", "done", "partial", "deferred", "blocked"]
        self.must_status_menu = ttk.Combobox(self.study_frame, textvariable=self.must_status_var,
                                             values=must_status_opts, width=12, font=_font(11), state="readonly")
        self.must_status_menu.grid(row=row, column=1, sticky="w", pady=3, padx=5)
        ttk.Label(self.study_frame, text="显式判定 Must 是否完成",
                  font=_font(9), foreground="gray").grid(row=row, column=2, sticky="w", padx=5)
        row += 1

        # ── 任务模式与支持层级 ────────────────────
        ttk.Label(self.study_frame, text="任务模式：",
                  font=_font(11)).grid(row=row, column=0, sticky="w", pady=3)
        self.task_mode_var = tk.StringVar(value="")
        task_mode_opts = [""] + storage.TASK_MODE_OPTIONS
        self.task_mode_menu = ttk.Combobox(self.study_frame, textvariable=self.task_mode_var,
                                           values=task_mode_opts, width=12, font=_font(11), state="readonly")
        self.task_mode_menu.grid(row=row, column=1, sticky="w", pady=3, padx=5)
        ttk.Label(self.study_frame, text="稳固 / 挑战",
                  font=_font(9), foreground="gray").grid(row=row, column=2, sticky="w", padx=5)
        row += 1

        ttk.Label(self.study_frame, text="支持层级：",
                  font=_font(11)).grid(row=row, column=0, sticky="w", pady=3)
        self.support_level_var = tk.StringVar(value="")
        sl_opts = [""] + storage.SUPPORT_LEVEL_OPTIONS
        self.support_level_menu = ttk.Combobox(self.study_frame, textvariable=self.support_level_var,
                                               values=sl_opts, width=14, font=_font(11), state="readonly")
        self.support_level_menu.grid(row=row, column=1, sticky="w", pady=3, padx=5)
        ttk.Label(self.study_frame, text="独立 / 查文档 / 与 AI 协作",
                  font=_font(9), foreground="gray").grid(row=row, column=2, sticky="w", padx=5)
        row += 1

        ttk.Label(self.study_frame, text="偏差原因：",
                  font=_font(11)).grid(row=row, column=0, sticky="w", pady=3)
        self.entry_variance_reason = ttk.Entry(self.study_frame, width=50, font=_font(11))
        self.entry_variance_reason.grid(row=row, column=1, columnspan=2, sticky="ew", pady=3, padx=5)
        row += 1

        # ── 备注 ─────────────────────────────────
        ttk.Label(self.study_frame, text="备注（可选）：",
                  font=_font(11)).grid(row=row, column=0, sticky="w", pady=3)
        self.entry_notes = ttk.Entry(self.study_frame, width=50, font=_font(11))
        self.entry_notes.grid(row=row, column=1, columnspan=2, sticky="ew", pady=3, padx=5)

        self.study_frame.columnconfigure(1, weight=1)

        # ── 自动填充：从 study-assistant 读取今日学习内容 ──
        self._today_assistant = {}
        self._duration_source = None
        self._assistant_duration_value = None
        try:
            self._today_assistant = get_today_assistant_time()
        except Exception:
            pass
        self._auto_fill_from_assistant()
        self._auto_fill_status_fields()

    def _build_rest_fields(self):
        ttk.Label(self.rest_frame, text="休息原因（可选）：",
                  font=_font(11)).pack(anchor="w", pady=5)
        self.entry_rest_reason = ttk.Entry(self.rest_frame, width=50, font=_font(11))
        self.entry_rest_reason.pack(fill=tk.X, padx=5, pady=5)

    def _auto_fill_from_assistant(self):
        """从 study-assistant 读取今日学习内容，预填 GUI 字段

        策略：
        - duration 为空 → 预填 study-assistant 统计的今日学习时长
        - content 为空 → 预填知识点标题
        - content 非空 → 不覆盖，只显示时间提示
        - 所属计划：始终尝试自动选择
        """
        topics = self._today_assistant.get("topics", [])
        if not topics:
            return

        hours = self._today_assistant.get("hours", 0)
        seconds = self._today_assistant.get("seconds", 0)
        if seconds <= 0:
            return

        # 1. 预填 duration（仅在用户未手动输入时）
        existing_duration = self.entry_duration.get().strip()
        if not existing_duration:
            self._assistant_duration_value = str(hours)
            self.entry_duration.insert(0, self._assistant_duration_value)
            self._duration_source = "study-assistant"
        else:
            self._duration_source = "manual"

        # 2. 预填 content（仅在用户未手动输入时）
        existing_content = self.entry_content.get().strip()
        if not existing_content:
            topic_titles = [t["topic_title"] for t in topics]
            auto_content = ", ".join(topic_titles)
            self.entry_content.insert(0, auto_content)

        # 3. 自动选择所属计划（如果所有知识点来自同一计划）
        plan_names = set(t["plan_name"] for t in topics)
        if len(plan_names) == 1:
            plan_name = plan_names.pop()
            if plan_name in self._plan_name_to_id and not self.plan_var.get():
                self.plan_var.set(plan_name)

        # 4. 在所有字段下方显示时间提示（蓝色小字）
        time_hint = f"已从 study-assistant 同步：时长 {hours}h，内容已自动填充（可编辑）"

        # 找到当前最大行号，在其后插入提示（避免与计划下拉框等 widget 冲突）
        max_row = 0
        for w in self.study_frame.winfo_children():
            info = w.grid_info()
            if info:
                max_row = max(max_row, int(info["row"]))
        hint_row = max_row + 1
        ttk.Label(self.study_frame, text=time_hint,
                  font=_font(9), foreground="#0078D7").grid(
            row=hint_row, column=1, columnspan=2, sticky="w", pady=(0, 3), padx=5)

    def _auto_fill_status_fields(self):
        """预填 STATUS 输入框：先从 STATUS.md 回读已有值，再从 study_trace 字段补充。

        优先级：STATUS.md 已有值 > study_trace 映射 > 留空
        """
        # ── 从 STATUS.md 回读 ──
        _status_today = {}
        _status_tomorrow = {}
        try:
            from study_trace.status_md import parse_status_md, get_status_path
            import datetime as _dt
            _entries = parse_status_md(get_status_path())
            _today_str = _dt.date.today().strftime("%Y-%m-%d")
            _tomorrow_str = (_dt.date.today() + _dt.timedelta(days=1)).strftime("%Y-%m-%d")
            _status_today = _entries.get(_today_str, {})
            _status_tomorrow = _entries.get(_tomorrow_str, {})
        except Exception:
            pass

        # ── 今日收尾：Done/Green/Blocked/Next ──
        # Done: STATUS.md → content
        if not self.entry_status_done.get().strip():
            val = _status_today.get("done", "").strip() or self.entry_content.get().strip()
            if val:
                self.entry_status_done.insert(0, val)

        # Green: 仅 STATUS.md
        if not self.entry_status_green.get().strip():
            val = _status_today.get("green", "").strip()
            if val:
                self.entry_status_green.insert(0, val)

        # Blocked: STATUS.md → stuck_point
        if not self.entry_status_blocked.get().strip():
            val = _status_today.get("blocked", "").strip() or self.entry_stuck.get().strip()
            if val:
                self.entry_status_blocked.insert(0, val)

        # Next: STATUS.md → next_start
        if not self.entry_status_next.get().strip():
            val = _status_today.get("next", "").strip() or self.entry_next.get().strip()
            if val:
                self.entry_status_next.insert(0, val)

        # ── 明日规划：Must/Should/Could ──
        if not self.entry_status_must.get().strip():
            val = _status_tomorrow.get("must", "").strip()
            if val:
                self.entry_status_must.insert(0, val)

        if not self.entry_status_should.get().strip():
            val = _status_tomorrow.get("should", "").strip()
            if val:
                self.entry_status_should.insert(0, val)

        if not self.entry_status_could.get().strip():
            val = _status_tomorrow.get("could", "").strip()
            if val:
                self.entry_status_could.insert(0, val)

    def _toggle_mode(self):
        if self.study_type.get() == "study":
            self.study_frame.pack(fill=tk.BOTH, padx=15, pady=5, expand=True)
            self.rest_frame.pack_forget()
        else:
            self.study_frame.pack_forget()
            self.rest_frame.pack(fill=tk.BOTH, padx=15, pady=5, expand=True)

    def _on_submit(self):
        # 防重复提交
        if self._submitting:
            return
        self._submitting = True
        self.btn_submit.config(state=tk.DISABLED)

        try:
            if self.study_type.get() == "study":
                record = self._collect_study_data()

                # 时间重叠校验：如果时长来自 study-assistant 预填，提醒用户
                ast_seconds = self._today_assistant.get("seconds", 0)
                if self._duration_source == "study-assistant" and ast_seconds > 0:
                    ast_hours = self._today_assistant.get("hours", 0)
                    msg = (
                        f"当前时长 {ast_hours}h 来自 study-assistant 自动填充。\n\n"
                        "如果 study-assistant 的 timeLog 已记录这个时间，"
                        "问卷时长与 assistant 时间会被视为两套数据，不自动合计。\n\n"
                        "请确认两者不重叠：\n"
                        "  • 不重叠 → 直接提交\n"
                        "  • 是同一段时间 → 建议修改时长（如减掉 assistant 已记的部分）或留空"
                    )
                    messagebox.showwarning("时间来源提醒", msg)

                # 睡眠不足提醒
                sleep_hours = record.get("sleep_hours")
                if sleep_hours is not None and sleep_hours < 7:
                    msg = (
                        f"睡眠时长 {sleep_hours}h 不足 7 小时。\n\n"
                        "建议明天降为保链日（1 块），优先补觉。"
                    )
                    messagebox.showwarning("睡眠不足提醒", msg)

                # 周日学习提醒
                import datetime as _dt_check
                if _dt_check.date.today().weekday() == 6:  # Sunday = 6
                    msg = (
                        "今天是周日，按学习铁律应该全天休息。\n\n"
                        "如果确实需要学习，请确认这是例外情况。"
                    )
                    messagebox.showwarning("周日提醒", msg)

                # block-hour 一致性校验
                blocks = record.get("blocks", [])
                duration_hours = record.get("duration_hours")
                if has_block_hour_mismatch(blocks, duration_hours):
                    block_hours = expected_block_hours(blocks)
                    msg = (
                        f"你勾选了 {len(blocks)} 个学习块（约 {block_hours}h），"
                        f"但填写时长为 {duration_hours}h。\n\n两者差距超过 1 小时，"
                        "请确认时长与实际学习时间一致。"
                    )
                    messagebox.showwarning("时长校验提醒", msg)
            else:
                record = self._collect_rest_data()

            storage.add_record(record)
            self.result = record
            # add_record 用当天日期，补上以便 run.py 打印
            import datetime as _dt
            self.result["date"] = _dt.date.today().strftime("%Y-%m-%d")
            # 标记文件是辅助性的，写入失败不应阻止提交成功
            try:
                storage.write_marker()
            except Exception:
                pass
            messagebox.showinfo("学习教练", "\u2705 已记录！\n\n下次打开 Reasonix 时我会分析。")
            self.root.destroy()
        except Exception as e:
            traceback.print_exc()  # 写入 stderr 供排查
            self._submitting = False
            self.btn_submit.config(state=tk.NORMAL)
            messagebox.showerror("错误", "\u274c 保存失败，详情已记录到日志（请截图报错信息给 Reasonix）。\n\n" + str(e))

    def _parse_sleep(self, raw: str):
        """解析睡眠时长（同 _parse_duration 逻辑）"""
        return self._parse_duration(raw)

    def _collect_study_data(self) -> dict:
        duration_entry_value = self.entry_duration.get()
        duration_raw = duration_entry_value.strip()
        duration_num = self._parse_duration(duration_raw)

        # The assistant warning only applies while its exact prefilled value remains.
        if (
            self._duration_source == "study-assistant"
            and duration_entry_value != self._assistant_duration_value
        ):
            self._duration_source = None

        # 输入校验 — 合并空字段检查，避免三条重复警告
        content_raw = self.entry_content.get().strip()
        blocks = sorted([i for i, v in self.block_vars.items() if v.get()])

        if duration_raw and duration_num is None:
            messagebox.showwarning("输入提示",
                f"时长 \"{duration_raw}\" 无法识别，请直接输入数字（如 2 或 2.5）。\n已将时长留空。")

        if not content_raw and not duration_raw and not blocks:
            # 三字段全空 → 记录将被算作"学习日"但无实质数据，提示确认
            messagebox.showwarning("输入提示",
                "学习内容、时长、学习块均为空。\n"
                "这条记录仍会计入学习天数，建议至少填写一项以便分析。")
        elif not duration_raw and not blocks:
            messagebox.showwarning("输入提示",
                "学习时长和学习块均未填写，建议至少填写一项。")

        # 扩展字段
        mastery_raw = self.mastery_var.get()
        mastery = int(mastery_raw.split()[0]) if mastery_raw else None
        material = sorted([o for o, v in self.material_vars.items() if v.get()]) or None
        action = sorted([o for o, v in self.action_vars.items() if v.get()]) or None
        sleep_raw = self.entry_sleep.get().strip()
        sleep_hours = self._parse_sleep(sleep_raw) if sleep_raw else None
        record_id = str(uuid.uuid4())[:8]

        return {
            "type": "study",
            "record_id": record_id,
            "duration_hours": duration_num,
            "duration_source": self._duration_source,
            "blocks": blocks,
            "content": content_raw,
            "category": " | ".join(sorted(o for o, v in self.category_vars.items() if v.get())),
            "plan_id": self._plan_name_to_id.get(self.plan_var.get()) if self.plan_var.get() else None,
            "stuck_point": self.entry_stuck.get().strip(),
            "next_start": self.entry_next.get().strip(),
            "status": self.status_var.get(),
            "mastery": mastery,
            "material_type": material,
            "action_type": action,
            "sleep_hours": sleep_hours,
            # study-assistant shows a cumulative snapshot, not this record's result.
            "exercise_correct": None,
            "exercise_total": None,
            "status_done": self.entry_status_done.get().strip(),
            "status_green": self.entry_status_green.get().strip(),
            "status_blocked": self.entry_status_blocked.get().strip(),
            "status_next": self.entry_status_next.get().strip(),
            "status_must": self.entry_status_must.get().strip(),
            "status_should": self.entry_status_should.get().strip(),
            "status_could": self.entry_status_could.get().strip(),
            "v7_task_ref": self.entry_v7_task_ref.get().strip() or None,
            "estimate_minutes": self._parse_int(self.entry_estimate.get().strip()),
            "must_status": self.must_status_var.get(),
            "variance_reason": self.entry_variance_reason.get().strip() or None,
            "task_mode": self.task_mode_var.get() or None,
            "support_level": self.support_level_var.get() or None,
            "rest_reason": "",
            "notes": self.entry_notes.get().strip(),
        }

    def _collect_rest_data(self) -> dict:
        return {
            "type": "rest",
            "record_id": str(uuid.uuid4())[:8],
            "duration_hours": None,
            "blocks": [],
            "content": "",
            "category": "",
            "stuck_point": "",
            "next_start": "",
            "status": "",
            "rest_reason": self.entry_rest_reason.get().strip(),
            "notes": "",
        }
