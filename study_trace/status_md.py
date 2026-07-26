"""
study_trace.status_md — STATUS.md 读写模块

STATUS.md 是学习计划 v7 的每日执行日志，格式如下：

    ## 2026-07-17（启动日）

    Must：在 Ubuntu 本机磁盘的 `~/work/linux-net-labs` 中编译并跑通一次 TCP echo
    Should：用 `ss -lntp` 看到 8080 监听端口。
    Could：初始化 Git 并提交第一个可运行版本。
    结束证据：编译命令和客户端收到 `Echo:` 的终端输出。

    ---

    Done：顺利了完成 could
    Green：单进程 echo 服务器客户端都跑通了
    Blocked：无
    Next：明天从多进程开始

字段说明：
    任务规划（分隔线前）：Must, Should, Could, 结束证据
    收尾四行（分隔线后）：Done, Green, Blocked, Next

用法：
    from study_trace.status_md import (
        get_status_path, parse_status_md, upsert_status_entry,
        write_today_review, write_tomorrow_plan, get_today_entry,
    )
"""

from __future__ import annotations
import os
import re
import datetime
from pathlib import Path

# ── 默认路径 ──────────────────────────────────────────

_DEFAULT_STATUS_PATH = Path("C:/.a/学习计划v7/STATUS.md")

# 环境变量可覆盖
_ENV_KEY = "STATUS_MD_PATH"


def get_status_path() -> Path | None:
    """获取 STATUS.md 路径。

    优先级：
    1. 环境变量 STATUS_MD_PATH
    2. 默认路径 C:/.a/学习计划v7/STATUS.md
    3. 都不存在返回 None（静默跳过同步）
    """
    env_path = os.environ.get(_ENV_KEY, "")
    if env_path:
        p = Path(env_path)
        if p.exists():
            return p
        # 环境变量指定但文件不存在 → 也返回路径（允许创建）
        return p
    # 检查默认路径
    if _DEFAULT_STATUS_PATH.exists():
        return _DEFAULT_STATUS_PATH
    # 默认路径目录存在就返回路径（允许创建），否则返回 None
    if _DEFAULT_STATUS_PATH.parent.exists():
        return _DEFAULT_STATUS_PATH
    return None


# ── 字段名常量 ────────────────────────────────────────

# 任务规划字段（分隔线前）
PLAN_FIELDS = ["must", "should", "could", "结束证据"]

# 收尾字段（分隔线后）
REVIEW_FIELDS = ["done", "green", "blocked", "next"]

# study_trace 记录中的显式 Must 结果；空值代表未知，不从 Done 文本推断。
MUST_STATUS_VALUES = {"done", "partial", "deferred", "blocked"}

# 所有字段（解析用）
ALL_FIELDS = PLAN_FIELDS + REVIEW_FIELDS

# ── 解析 ──────────────────────────────────────────────

# 匹配条目头部：## 2026-07-17 或 ## 2026-07-17（启动日）
_ENTRY_HEADER_RE = re.compile(r"^##\s+(\d{4}-\d{2}-\d{2})")

# 匹配字段行：字段名：值 或 字段名：\n多行内容
_FIELD_LINE_RE = re.compile(r"^(Must|Should|Could|Done|Green|Blocked|Next|结束证据)[：:]\s*(.*)")

# 分隔线
_SEPARATOR_RE = re.compile(r"^---\s*$")

# STATUS.md 缓存（进程级，30 秒 TTL 避免重复文件 I/O 挂起）
_STATUS_MD_CACHE: dict[str, tuple[float, dict[str, dict[str, str]]]] = {}
_STATUS_CACHE_TTL = 30.0


def _invalidate_status_cache(path: Path) -> None:
    """Drop only the cache entry for a STATUS.md file that was written."""
    _STATUS_MD_CACHE.pop(str(path.resolve()), None)


def parse_status_md(path: Path | str | None = None) -> dict[str, dict[str, str]]:
    """解析 STATUS.md，返回按日期组织的字典。

    使用进程级缓存（30 秒 TTL）避免频繁文件 I/O。
    """
    import time as _time
    if path is None:
        path = get_status_path()
    if path is None:
        return {}
    path = Path(path)
    cache_key = str(path.resolve())
    now = _time.time()
    cached = _STATUS_MD_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _STATUS_CACHE_TTL:
        return cached[1]
    if not path.exists():
        return {}
    try:
        text = path.read_text(encoding="utf-8")
        result = _parse_text(text)
        _STATUS_MD_CACHE[cache_key] = (now, result)
        return result
    except (OSError, UnicodeDecodeError) as e:
        from study_trace.storage import _log
        _log(f"读取 STATUS.md 失败: {e}")
        return {}


def _parse_text(text: str) -> dict[str, dict[str, str]]:
    """解析 STATUS.md 文本内容

    多行值续接改为「列表累积 + 末尾一次性 join」，将时间复杂度从
    O(n^2)（每行都把已累积字符串整体复制一遍）降为 O(n)，避免超大
    STATUS.md（如某条目含数万行内容）解析时卡死。
    """
    entries: dict[str, dict[str, str]] = {}
    current_date: str | None = None
    current_entry: dict[str, str] | None = None
    current_field: str | None = None
    current_lines: list[str] = []  # 当前字段的多行续接内容

    def _flush_field() -> None:
        """把已累积的多行续接内容写回当前字段，并清空累积缓冲。"""
        nonlocal current_lines
        if current_entry is not None and current_field is not None and current_lines:
            current_entry[current_field] = "\n".join(current_lines)
        current_lines = []

    for line in text.splitlines():
        # 检查条目头部
        m = _ENTRY_HEADER_RE.match(line)
        if m:
            _flush_field()
            current_date = m.group(1)
            # 提取标题（## 后面的完整内容）
            title = line.lstrip("#").strip()
            current_entry = {"title": title}
            entries[current_date] = current_entry
            current_field = None
            continue

        if current_entry is None:
            continue

        # 检查分隔线
        if _SEPARATOR_RE.match(line):
            _flush_field()
            current_field = None
            continue

        # 检查字段行
        m = _FIELD_LINE_RE.match(line)
        if m:
            _flush_field()
            field_name = m.group(1).lower() if m.group(1) != "结束证据" else "结束证据"
            value = m.group(2).strip()
            current_entry[field_name] = value
            current_field = field_name
            # 以字段行自身取值作为多行续接的起点（含空串，与历史行为一致）
            current_lines = [value]
            continue

        # 多行值续接（Could 的列表项等）
        stripped = line.strip()
        if stripped and current_field:
            current_lines.append(stripped)
            continue

    _flush_field()
    return entries


def get_today_entry(path: Path | str | None = None) -> dict[str, str] | None:
    """获取今天的 STATUS 条目，不存在返回 None"""
    today = datetime.date.today().strftime("%Y-%m-%d")
    entries = parse_status_md(path)
    return entries.get(today)


def get_entry(path: Path | str | None, date_str: str) -> dict[str, str] | None:
    """获取指定日期的 STATUS 条目"""
    entries = parse_status_md(path)
    return entries.get(date_str)


# ── 写入 ──────────────────────────────────────────────

def _format_field(key: str, value: str) -> str:
    """格式化一个字段行。多行值每行加缩进。"""
    display_name = {
        "must": "Must",
        "should": "Should",
        "could": "Could",
        "done": "Done",
        "green": "Green",
        "blocked": "Blocked",
        "next": "Next",
        "结束证据": "结束证据",
    }.get(key, key.capitalize())

    if not value:
        return f"{display_name}："

    if "\n" in value:
        # 保持首行在字段后面，后续行作为独立行
        lines = value.split("\n")
        result = f"{display_name}：{lines[0]}"
        for extra in lines[1:]:
            result += f"\n{extra}"
        return result
    else:
        return f"{display_name}：{value}"


def _format_entry(date_str: str, fields: dict[str, str], existing_title: str | None = None) -> str:
    """格式化一个完整的 STATUS 条目。

    Args:
        date_str: 日期字符串 YYYY-MM-DD
        fields: 字段字典，键为小写英文名
        existing_title: 已有标题（保留原标题中的注释如"启动日"）
    """
    title = existing_title or date_str

    lines = [f"## {title}", ""]

    # 任务规划区
    for key in ["must", "should", "could", "结束证据"]:
        if key == "结束证据":
            val = fields.get(key, fields.get("end_evidence", ""))
        else:
            val = fields.get(key, "")
        if val or key == "must":  # Must 总是输出（即使空）
            lines.append(_format_field(key, val))
        elif key in fields:
            lines.append(_format_field(key, val))

    # 分隔线
    lines.append("")
    lines.append("---")
    lines.append("")

    # 收尾区
    for key in ["done", "green", "blocked", "next"]:
        val = fields.get(key, "")
        lines.append(_format_field(key, val))

    return "\n".join(lines)


def _atomic_write_text(path: Path, data: str):
    """原子写入文本文件（tmp+replace 模式）"""
    tmp = path.with_suffix(f".tmp.{os.getpid()}")
    tmp.write_text(data, encoding="utf-8")
    try:
        with tmp.open("rb") as f:
            os.fsync(f.fileno())
    except OSError:
        pass
    tmp.replace(path)


def upsert_status_entry(
    path: Path | str | None = None,
    date_str: str | None = None,
    fields: dict[str, str] | None = None,
):
    """更新或创建 STATUS.md 中某一天的条目。

    策略：
    - 如果该日期条目已存在 → 更新指定字段（已有值不覆盖，除非新值非空）
    - 如果不存在 → 按日期插入；日期最新时追加到文件末尾
    - 文件不存在 → 创建新文件

    Args:
        path: STATUS.md 路径，None 则自动检测
        date_str: 日期 YYYY-MM-DD，None 则为今天
        fields: 要更新的字段字典，键为小写英文名（must/should/could/done/green/blocked/next）
    """
    if path is None:
        path = get_status_path()
    if path is None:
        return  # 静默跳过：路径不可用
    path = Path(path)
    if date_str is None:
        date_str = datetime.date.today().strftime("%Y-%m-%d")
    if fields is None:
        fields = {}

    # 过滤空值
    clean_fields = {k: v for k, v in fields.items() if v}

    if not clean_fields:
        return  # 没有数据要写入

    if path.exists():
        text = path.read_text(encoding="utf-8")
        entries = _parse_text(text)
        existing = entries.get(date_str)

        if existing:
            # 更新已有条目：合并字段
            existing.update(clean_fields)
            new_text = _replace_entry_in_text(text, date_str, existing)
            _atomic_write_text(path, new_text)
            _invalidate_status_cache(path)
            return

    # 条目不存在 → 追加
    # 创建包含所有规划字段 + 收尾字段的条目
    entry_fields: dict[str, str] = {}
    # 从已有条目获取可能的前一天遗留的 must/should/could
    existing_entries = parse_status_md(path) if path.exists() else {}
    existing = existing_entries.get(date_str, {})
    entry_fields.update(existing)
    entry_fields.update(clean_fields)

    entry_text = _format_entry(date_str, entry_fields)
    _insert_entry_chronologically(path, date_str, entry_text)
    _invalidate_status_cache(path)


def _replace_entry_in_text(text: str, date_str: str, fields: dict[str, str]) -> str:
    """在完整文本中替换指定日期的条目。

    使用正则找到该条目块，然后用格式化后的新条目替换。
    """
    # 匹配从 ## YYYY-MM-DD 开始到下一个 ## 或文件结尾的整个条目
    pattern = re.compile(
        r"(^##\s+" + re.escape(fields.get("title", date_str)) + r".*?)(?=\n##\s|\Z)",
        re.MULTILINE | re.DOTALL,
    )
    existing_title = fields.get("title")
    new_entry = _format_entry(date_str, fields, existing_title)

    if pattern.search(text):
        return pattern.sub(new_entry, text, count=1)
    else:
        # 找不到精确匹配 → 尝试只按日期匹配
        pattern2 = re.compile(
            r"(^##\s+" + re.escape(date_str) + r".*?)(?=\n##\s|\Z)",
            re.MULTILINE | re.DOTALL,
        )
        return pattern2.sub(new_entry, text, count=1)


def _append_to_file(path: Path, entry_text: str):
    """向文件末尾追加条目，保持与前一条目的间距"""
    if path.exists():
        content = path.read_text(encoding="utf-8")
        # 确保末尾有足够空行
        if not content.endswith("\n\n"):
            if content.endswith("\n"):
                entry_text = "\n" + entry_text
            else:
                entry_text = "\n\n" + entry_text
        _atomic_write_text(path, content.rstrip("\n") + "\n\n" + entry_text)
    else:
        # 新文件：加上文件头
        header = "# STATUS\n\n"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(header + entry_text, encoding="utf-8")


def _insert_entry_chronologically(path: Path, date_str: str, entry_text: str):
    """按日期插入新条目，同时保留文件头和已有条目的原始格式。"""
    if not path.exists():
        _append_to_file(path, entry_text)
        return

    content = path.read_text(encoding="utf-8")
    for match in re.finditer(r"^##\s+(\d{4}-\d{2}-\d{2})", content, re.MULTILINE):
        if match.group(1) <= date_str:
            continue
        before = content[:match.start()].rstrip("\n")
        after = content[match.start():].lstrip("\n")
        new_content = before + "\n\n" + entry_text.rstrip("\n") + "\n\n" + after
        _atomic_write_text(path, new_content)
        return

    _append_to_file(path, entry_text)


# ── 便捷函数 ──────────────────────────────────────────

def write_today_review(
    done: str = "",
    green: str = "",
    blocked: str = "",
    next_start: str = "",
    path: Path | str | None = None,
    date_str: str | None = None,
):
    """写入指定日期的收尾四行（默认今天）。

    通常在 study_trace GUI 提交时调用。
    """
    target_date = date_str or datetime.date.today().strftime("%Y-%m-%d")
    datetime.date.fromisoformat(target_date)
    fields = {}
    if done:
        fields["done"] = done
    if green:
        fields["green"] = green
    if blocked:
        fields["blocked"] = blocked
    if next_start:
        fields["next"] = next_start
    if fields:
        upsert_status_entry(path, target_date, fields)


def write_tomorrow_plan(
    must: str = "",
    should: str = "",
    could: str = "",
    path: Path | str | None = None,
    base_date: str | None = None,
):
    """写入指定基准日期次日的 Must/Should/Could 任务规划。

    通常在 study_trace GUI 提交时调用（为明天规划）。
    """
    base = datetime.date.fromisoformat(base_date) if base_date else datetime.date.today()
    tomorrow = (base + datetime.timedelta(days=1)).strftime("%Y-%m-%d")
    fields = {}
    if must:
        fields["must"] = must
    if should:
        fields["should"] = should
    if could:
        fields["could"] = could
    if fields:
        upsert_status_entry(path, tomorrow, fields)


def _get_must_status_for_date(date_str: str, records=None) -> str | None:
    """从学习记录中读取指定日期最新的显式 Must 结果。"""
    if records is None:
        try:
            from study_trace.storage import load_all
            records = load_all()
        except Exception:
            return None

    candidates = [
        record for record in records
        if record.get("date") == date_str and record.get("type") == "study"
    ]
    candidates.sort(
        key=lambda record: record.get("created_at", ""), reverse=True
    )
    for record in candidates:
        candidate = record.get("must_status")
        if candidate in MUST_STATUS_VALUES:
            return candidate
    return None


def compare_plan_vs_actual(path: Path | str | None = None) -> dict:
    """对比今天计划 vs 实际完成情况。

    Returns:
        {
            "date": "2026-07-18",
            "plan": {"must": "...", "should": "...", "could": "..."},
            "actual": {"done": "...", "green": "...", "blocked": "...", "next": "..."},
            "must_status": "done" | "partial" | "deferred" | "blocked" | None,
            "must_done": True/False/None,  # None = 没有显式结果，不能判断
        }
    """
    today = datetime.date.today().strftime("%Y-%m-%d")
    entry = get_today_entry(path)
    if not entry:
        return {
            "date": today,
            "plan": {},
            "actual": {},
            "must_status": None,
            "must_done": None,
        }

    plan = {k: entry.get(k, "") for k in ["must", "should", "could"] if entry.get(k)}
    actual = {k: entry.get(k, "") for k in ["done", "green", "blocked", "next"] if entry.get(k)}

    # Must 结果必须来自显式 must_status；Done 文本可能只是部分收尾，
    # 不能再仅凭非空推断 Must 已完成。
    must_status = None
    if entry.get("must"):
        candidate = entry.get("must_status")
        if candidate in MUST_STATUS_VALUES:
            must_status = candidate
        else:
            must_status = _get_must_status_for_date(today)

    must_done = (must_status == "done") if must_status else None

    return {
        "date": today,
        "plan": plan,
        "actual": actual,
        "must_status": must_status,
        "must_done": must_done,
    }
