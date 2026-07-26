"""
study_trace.storage - 数据存储层

数据模型（data/study_log.json）：
{
  "version": 1,
  "records": [
    {
      "date": "2026-07-03",          // 自动填充
      "weekday": "周五",              // 自动填充
      "created_at": "2026-07-03 21:00:00",  // 自动填充
      "type": "study",               // "study" | "rest"
      // 学习日字段：
      "duration_hours": 4.5,         // 浮点数
      "blocks": [1, 2, 4],           // 完成的学习块编号
      "content": "学习内容",
      "category": "理论 | 编码 | 刷题 | 复习 | 项目 | 面试准备",
      "stuck_point": "卡住的问题",
      "next_start": "明天的起点",
      "status": "流畅 | 一般 | 吃力 | 不想学",
      // 扩展字段（v1 可选，向后兼容）：
      "mastery": 3,                  // 自评掌握度 1-5
      "material_type": ["教材/文档", "视频教程"],  // 学习材料类型（多选数组）
      "action_type": ["跟敲代码", "调试/排查"],    // 学习动作（多选数组）
      "sleep_hours": 7.5,            // 前一晚睡眠时长
      "exercise_correct": 5,       // 可选，练习正确题数
      "exercise_total": 8,         // 可选，练习总题数
      // 低负担估时校准字段（可选）：
      "v7_task_ref": "phase-2/wk-05",  // v7 计划任务引用（不替代 plan_id）
      "estimate_minutes": 120,       // 预估所需分钟数（用于时间校准）
      "must_status": "done | partial | deferred | blocked | \"\"",  // Must 结果判定
      "variance_reason": "低估了调试时间",  // 估时偏差原因（自由文本）
      // 任务模式与支持层级（可选）：
      "task_mode": "稳固 | 挑战",         // 任务难度/强度倾向
      "support_level": "独立 | 查文档 | 与 AI 协作",  // 完成时的自主程度
      // STATUS.md 同步字段（可选）：
      "status_green": "最后一个可运行 commit",    // Green 字段
      "status_must": "明天必须完成的任务",          // Must 字段（明日规划）
      "status_should": "明天应该做的",             // Should 字段
      "status_could": "明天可选的",                // Could 字段
      // 休息日字段：
      "rest_reason": "休息原因",
      // 公共字段：
      "notes": "备注"
    }
  ]
}

查询接口（供 AI 使用）：
  load_all()              -> list      全部记录（新->旧）
  get_latest()            -> dict      最新一条
  get_records_since(days) -> list      最近 N 天
  count_records()         -> int       总数
"""

from __future__ import annotations
import json
import datetime
import math
import sys
import shutil
import traceback
import os
import errno
import time
from pathlib import Path

_BASE = Path(__file__).parent.parent
BASE = _BASE  # 公开别名
_DATA_DIR_ENV = "STUDY_TRACE_DATA_DIR"
_DATA_DIR: Path | None = (
    Path(os.environ[_DATA_DIR_ENV]) if os.environ.get(_DATA_DIR_ENV) else None
)  # 可注入的数据目录（用于测试或隔离运行）


def get_data_dir() -> Path:
    if _DATA_DIR is not None:
        return _DATA_DIR
    return _BASE / "data"


def set_data_dir(path: Path | str | None):
    """注入自定义数据目录，并同步切换所有运行时文件路径。

    ``STUDY_TRACE_DATA_DIR`` 适合 CLI/子进程测试；直接调用本函数适合
    同进程测试。日志、锁、marker 和默认画像状态必须跟随数据目录，否则
    测试会污染真实项目文件。显式指定的画像状态文件不会被覆盖。
    """
    global _DATA_DIR, DATA_DIR, DATA_FILE
    global MARKER_FILE, LOG_DIR, DAILY_LOG_FILE, DAILY_LOG_LEGACY_FILE
    global ERROR_LOG_FILE, _SYSTEM_LOG_FILE, _LOCK_FILE

    previous_data_dir = globals().get("DATA_DIR")
    try:
        from study_trace import analyze as _analyze
        previous_summary_file = getattr(_analyze, "SUMMARY_FILE", None)
    except (ImportError, AttributeError):
        _analyze = None
        previous_summary_file = None

    _DATA_DIR = Path(path) if path is not None else (
        Path(os.environ[_DATA_DIR_ENV]) if os.environ.get(_DATA_DIR_ENV) else None
    )
    DATA_DIR = get_data_dir()
    DATA_FILE = DATA_DIR / "study_log.json"
    runtime_root = DATA_DIR.parent
    MARKER_FILE = runtime_root / ".reasonix" / "pending-checkin.json"
    LOG_DIR = runtime_root / "logs"
    DAILY_LOG_FILE = LOG_DIR / "每日学习日志.md"
    DAILY_LOG_LEGACY_FILE = LOG_DIR / "每日学习日志.legacy.md"
    ERROR_LOG_FILE = runtime_root / ".reasonix" / "summary-error.log"
    _SYSTEM_LOG_FILE = LOG_DIR / "system.log"
    _LOCK_FILE = DATA_DIR / ".write.lock"

    # 默认画像状态随运行时根目录移动；用户显式注入的路径保持不变。
    try:
        from study_trace import profile as _profile

        previous_runtime_root = (
            previous_data_dir.parent if previous_data_dir is not None else _BASE
        )
        previous_default_profile_file = (
            previous_runtime_root / ".reasonix" / "profile-state.json"
        )
        if _profile.PROFILE_STATE_FILE == previous_default_profile_file:
            _profile.set_profile_state_file(
                runtime_root / ".reasonix" / "profile-state.json"
            )
    except (ImportError, AttributeError):
        pass

    # 若 analyze 仍使用默认摘要路径，让它随数据目录一起移动；用户显式
    # 指定过其他摘要路径时保留该自定义设置。
    if (
        _analyze is not None
        and previous_summary_file is not None
        and previous_data_dir is not None
        and previous_summary_file == previous_data_dir / "summary.json"
    ):
        _analyze.SUMMARY_FILE = DATA_DIR / "summary.json"


DATA_DIR = get_data_dir()
DATA_FILE = DATA_DIR / "study_log.json"
MARKER_FILE = DATA_DIR.parent / ".reasonix" / "pending-checkin.json"

SUPPORTED_VERSION = 1  # 当前支持的 JSON schema 版本


class StorageCorruptionError(RuntimeError):
    """主记录和备份均无法读取，必须人工恢复后才能继续写入。"""

# ── 数据模式 ──────────────────────────────────────────

BLOCK_NAMES = {
    1: "块① 07:15-08:45",
    2: "块② 09:00-10:30",
    3: "块③ 10:45-12:15",
    4: "块④ 14:10-15:40",
    5: "块⑤ 19:00-20:30",
    6: "块⑥ 20:40-22:10",
    7: "块⑦ 22:20-23:50",
}

# 允许的最大块编号（可在此扩充分配自定义块）
MAX_BLOCK = 12

STATUS_OPTIONS = ["流畅", "一般", "吃力", "不想学"]
CATEGORY_OPTIONS = ["理论", "编码", "刷题", "复习", "项目", "面试准备"]

# 新增：Must 结果判定枚举（显式判定，不靠 Done 空/非空推断）
MUST_STATUS_OPTIONS = ["done", "partial", "deferred", "blocked", ""]

# 任务模式：用户选择的日型倾向
TASK_MODE_OPTIONS = ["稳固", "挑战"]

# 支持层级：完成该记录时的自主程度
SUPPORT_LEVEL_OPTIONS = ["独立", "查文档", "与 AI 协作"]

# 新增：学习材料类型（Phase 1 字段扩展）
MATERIAL_OPTIONS = [
    "教材/文档",
    "视频教程",
    "博客/文章",
    "编码练习",
    "刷题",
    "项目实战",
    "AI 对话学习",
    "其他",
]

# 新增：学习动作类型（行为维度，区分"用什么材料学"和"怎么学"）
ACTION_OPTIONS = [
    "观看",
    "阅读",
    "跟敲代码",
    "独立编码",
    "做题/练习",
    "调试/排查",
    "复习回顾",
    "项目开发",
    "AI 对话",
    "整理笔记",
]

# 新增：自评掌握度（1-5，替代/补充 status 的量化维度）
MASTERY_OPTIONS = {
    1: "★☆☆☆☆ 几乎没懂",
    2: "★★☆☆☆ 大概理解",
    3: "★★★☆☆ 基本掌握",
    4: "★★★★☆ 比较熟练",
    5: "★★★★★ 完全掌握可教别人",
}

WEEKDAY_CN = {
    0: "周一", 1: "周二", 2: "周三", 3: "周四",
    4: "周五", 5: "周六", 6: "周日",
}


# ── 日志 ──────────────────────────────────────────────

LOG_DIR = DATA_DIR.parent / "logs"
DAILY_LOG_FILE = LOG_DIR / "每日学习日志.md"
DAILY_LOG_LEGACY_FILE = LOG_DIR / "每日学习日志.legacy.md"
ERROR_LOG_FILE = DATA_DIR.parent / ".reasonix" / "summary-error.log"
_SYSTEM_LOG_FILE = LOG_DIR / "system.log"


def _log(msg: str):
    """统一日志输出（时间戳 + 消息到 stderr，同时持久化到 logs/system.log）"""
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] [study_trace] {msg}"
    print(line, file=sys.stderr, flush=True)
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with open(_SYSTEM_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass  # 日志写入失败不影响主流程


# ── 原子写入 ──────────────────────────────────────────

_ATOMIC_REPLACE_ATTEMPTS = 4
_ATOMIC_REPLACE_DELAY_SECONDS = 0.05


def _replace_with_retry(source: Path, target: Path) -> None:
    """Retry transient sharing violations without weakening atomic replacement."""
    for attempt in range(_ATOMIC_REPLACE_ATTEMPTS):
        try:
            source.replace(target)
            return
        except PermissionError:
            if attempt + 1 >= _ATOMIC_REPLACE_ATTEMPTS:
                raise
            time.sleep(_ATOMIC_REPLACE_DELAY_SECONDS * (attempt + 1))
        except OSError as error:
            # Windows sharing/lock violations are sometimes surfaced as a plain
            # OSError instead of PermissionError.
            if (
                os.name != "nt"
                or getattr(error, "winerror", None) not in {5, 32, 33}
                or attempt + 1 >= _ATOMIC_REPLACE_ATTEMPTS
            ):
                raise
            time.sleep(_ATOMIC_REPLACE_DELAY_SECONDS * (attempt + 1))


def atomic_write(path: Path, data: str):
    """先写临时文件再重命名，保证写入原子性（进程被杀不会留下半截文件）"""
    tmp = path.with_suffix(f".tmp.{os.getpid()}")
    try:
        tmp.write_text(data, encoding="utf-8")
        # fsync：确保数据已落盘再 rename
        try:
            with tmp.open("rb") as f:
                os.fsync(f.fileno())
        except OSError:
            pass
        _replace_with_retry(tmp, path)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _create_backup(path: Path):
    """写入成功后创建 .bak 备份用于灾难恢复"""
    bak = path.with_suffix(".json.bak")
    try:
        shutil.copy2(path, bak)
    except OSError as e:
        _log(f"备份 {path.name} 失败: {e}")


# ── 版本迁移 ──────────────────────────────────────────

def upgrade(raw: dict) -> dict:
    """数据版本升级迁移。修改 raw 字典和 version，返回升级后的数据。

    每次升级后 version 递增。当前支持的版本为 1。
    目前只有 v1 一个版本，此函数作为基础设施预留。
    """
    ver = raw.get("version", 0)
    if isinstance(ver, bool) or not isinstance(ver, int) or ver < 0:
        raise ValueError(f"schema 版本必须是非负整数，收到 {ver!r}")
    if ver > SUPPORTED_VERSION:
        raise ValueError(
            f"schema 版本 {ver} 高于当前支持的 {SUPPORTED_VERSION}，拒绝降级读取"
        )

    if ver == SUPPORTED_VERSION:
        return raw

    if ver < 1:
        # v0 → v1：确保必需字段存在
        for r in raw.get("records", []):
            r.setdefault("type", "study")
            r.setdefault("duration_hours", None)
            r.setdefault("blocks", [])
            r.setdefault("content", "")
            r.setdefault("category", "")
            r.setdefault("stuck_point", "无")
            r.setdefault("status", "")
            r.setdefault("rest_reason", "")
            r.setdefault("notes", "")
            # v1 新增可选字段（安全缺省）
            r.setdefault("v7_task_ref", None)
            r.setdefault("estimate_minutes", None)
            r.setdefault("must_status", "")
            r.setdefault("variance_reason", None)
            r.setdefault("task_mode", None)
            r.setdefault("support_level", None)
        ver = 1

    raw["version"] = ver
    _log(f"数据已升级到 v{ver}")
    return raw


# ── 读写 ──────────────────────────────────────────────

def _read_data_document(path: Path) -> dict:
    """读取并检查记录文件的顶层 JSON 结构。"""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("顶层 JSON 必须是对象")
    records = raw.get("records")
    if not isinstance(records, list):
        raise ValueError("records 必须是列表")
    return raw


def _upgrade_document_if_needed(raw: dict) -> tuple[dict, bool]:
    """在内存中校验并升级文档，返回 ``(文档, 是否升级)``。"""
    version = raw.get("version")
    if version == SUPPORTED_VERSION:
        return raw, False

    try:
        upgraded = upgrade(raw)
    except (TypeError, ValueError) as error:
        raise ValueError(f"schema 版本无效: {error}") from error

    if upgraded.get("version") != SUPPORTED_VERSION:
        raise ValueError(f"升级后 schema 版本仍无效: {upgraded.get('version')!r}")
    return upgraded, True


def _load_records_from_document(raw: dict) -> list:
    """处理版本升级、持久化主文件并返回记录列表。"""
    original_version = raw.get("version")
    upgraded, changed = _upgrade_document_if_needed(raw)
    if changed:
        _log(f"检测到 schema 版本 {original_version}，尝试升级到 {SUPPORTED_VERSION}")
        atomic_write(
            DATA_FILE,
            json.dumps(upgraded, ensure_ascii=False, indent=2),
        )
        _create_backup(DATA_FILE)
    return upgraded["records"]


def _restore_from_backup(load_error: Exception) -> list:
    """从有效备份恢复损坏主文件；无有效备份时拒绝继续。"""
    backup = DATA_FILE.with_suffix(".json.bak")
    _log(f"读取 {DATA_FILE.name} 失败: {load_error}; 尝试从 {backup.name} 恢复")
    if not backup.exists():
        _log(f"未找到 {backup.name}，无法自动恢复")
        raise StorageCorruptionError(
            f"{DATA_FILE.name} 已损坏且没有可用备份；原文件已保留，请先人工恢复"
        ) from load_error

    try:
        backup_text = backup.read_text(encoding="utf-8")
        raw = json.loads(backup_text)
        if not isinstance(raw, dict) or not isinstance(raw.get("records"), list):
            raise ValueError("备份顶层结构无效")
        restored_document, _ = _upgrade_document_if_needed(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as backup_error:
        _log(f"主文件和备份均无法读取: {backup_error}")
        raise StorageCorruptionError(
            f"{DATA_FILE.name} 与 {backup.name} 均无法读取；文件已保留，请先人工恢复"
        ) from backup_error

    try:
        atomic_write(
            DATA_FILE,
            json.dumps(restored_document, ensure_ascii=False, indent=2),
        )
    except OSError as restore_error:
        _log(f"备份有效但恢复主文件失败: {restore_error}")
        return restored_document["records"]

    _log(f"已从 {backup.name} 恢复 {DATA_FILE.name}，备份已保留")
    return restored_document["records"]


def load_all() -> list:
    """读取全部记录，按日期倒序（新→旧）。

    文件缺失时返回空列表；主文件损坏或顶层结构不正确时，自动尝试
    ``.json.bak``。恢复过程不会覆盖该备份文件；两者都不可用时抛出
    ``StorageCorruptionError``，避免后续保存把读取失败误当成空数据库。
    """
    if not DATA_FILE.exists():
        return []
    try:
        raw = _read_data_document(DATA_FILE)
        return _load_records_from_document(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as error:
        return _restore_from_backup(error)


# ── 文件锁（防止并发写入导致更新丢失）──────────────

_LOCK_FILE = DATA_DIR / ".write.lock"
_LOCK_TIMEOUT = 30.0
_LOCK_POLL_INTERVAL = 0.1


def _try_lock_handle(handle) -> bool:
    """Try to acquire byte zero using the native process-scoped file lock."""
    handle.seek(0)
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except (BlockingIOError, PermissionError):
        return False
    except OSError as error:
        if error.errno in {errno.EACCES, errno.EAGAIN} or getattr(
            error, "winerror", None
        ) in {32, 33, 36}:
            return False
        raise


def _unlock_handle(handle) -> None:
    handle.seek(0)
    if os.name == "nt":
        import msvcrt

        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _open_lock_handle():
    fd = os.open(_LOCK_FILE, os.O_CREAT | os.O_RDWR)
    handle = os.fdopen(fd, "r+b", buffering=0)
    if handle.seek(0, os.SEEK_END) == 0:
        handle.write(b"\0")
    return handle


def _acquire_write_lock():
    """获取由操作系统持有的写锁；进程退出时锁会自动释放。"""
    _LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + _LOCK_TIMEOUT
    while time.monotonic() < deadline:
        handle = None
        acquired = False
        try:
            handle = _open_lock_handle()
            if _try_lock_handle(handle):
                metadata = json.dumps(
                    {"pid": os.getpid(), "acquiredAt": time.time()},
                    ensure_ascii=True,
                ).encode("ascii")
                handle.seek(1)
                handle.truncate()
                handle.write(metadata)
                acquired = True
                return handle
        except PermissionError:
            pass
        finally:
            if handle is not None and not handle.closed and not acquired:
                # Every failed attempt must close its descriptor. Closing also
                # releases a lock if metadata persistence raised an exception.
                try:
                    handle.close()
                except OSError:
                    pass
        time.sleep(_LOCK_POLL_INTERVAL)
    raise RuntimeError(f"无法获取写入锁（{_LOCK_TIMEOUT}s 超时），可能有其他进程正在写数据")


def _release_write_lock(handle):
    """释放当前调用者持有的原生写锁。"""
    if handle is None or handle.closed:
        return
    try:
        _unlock_handle(handle)
    finally:
        try:
            handle.close()
        except OSError:
            pass

# ── 数据校验 ──────────────────────────────────────────

VALID_STATUSES = set(STATUS_OPTIONS) | {"", "未记录"}
VALID_TYPES = {"study", "rest"}


def _is_finite_number(value) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _validate_optional_text(record: dict, field: str, issues: list[str], prefix: str) -> None:
    value = record.get(field)
    if value is not None and not isinstance(value, str):
        issues.append(f"{prefix}{field} 应为文本，收到 {value!r}")


def _validate_optional_tags(
    record: dict,
    field: str,
    allowed: list[str],
    issues: list[str],
    prefix: str,
) -> None:
    value = record.get(field)
    if value is None or value == "":
        return
    if isinstance(value, str):
        items = [value]
    elif isinstance(value, list):
        items = value
    else:
        issues.append(f"{prefix}{field} 应为文本或文本列表，收到 {value!r}")
        return

    for item in items:
        if not isinstance(item, str):
            issues.append(f"{prefix}{field} 包含非文本值: {item!r}")
        elif item not in allowed:
            issues.append(f"{prefix}{field} 包含无效值: {item!r}")


def validate_record(record: dict, index: int | None = None) -> list[str]:
    """校验单条记录，返回问题列表（空列表表示可安全写入）。"""
    issues: list[str] = []
    prefix = f"[{index}] " if index is not None else ""

    if not isinstance(record, dict):
        return [f"{prefix}记录必须是对象，收到 {type(record).__name__}"]

    t = record.get("type")
    if t not in VALID_TYPES:
        issues.append(f"{prefix}type 应为 study/rest，收到 {t!r}")

    date = record.get("date")
    if not isinstance(date, str) or not date:
        issues.append(f"{prefix}缺少有效 date 字段")
    else:
        try:
            datetime.date.fromisoformat(date)
        except ValueError:
            issues.append(f"{prefix}date 必须为 YYYY-MM-DD，收到 {date!r}")

    if t == "study":
        status = record.get("status")
        if status is not None and (not isinstance(status, str) or status not in VALID_STATUSES):
            issues.append(f"{prefix}status 值无效: {status!r}")

        dh = record.get("duration_hours")
        if dh is not None and (not _is_finite_number(dh) or dh < 0):
            issues.append(f"{prefix}duration_hours 无效: {dh!r}")

        blocks = record.get("blocks", [])
        if not isinstance(blocks, list):
            issues.append(f"{prefix}blocks 应为列表")
        else:
            seen_blocks = set()
            for b in blocks:
                if isinstance(b, bool) or not isinstance(b, int) or b < 1 or b > MAX_BLOCK:
                    issues.append(f"{prefix}blocks 包含无效编号: {b}")
                elif b in seen_blocks:
                    issues.append(f"{prefix}blocks 包含重复编号: {b}")
                seen_blocks.add(b)

        mastery = record.get("mastery")
        if mastery is not None and (
            isinstance(mastery, bool)
            or not isinstance(mastery, int)
            or mastery < 1
            or mastery > 5
        ):
            issues.append(f"{prefix}mastery 应为 1-5 整数，收到 {mastery!r}")

        sleep_hours = record.get("sleep_hours")
        if sleep_hours is not None and (not _is_finite_number(sleep_hours) or sleep_hours < 0):
            issues.append(f"{prefix}sleep_hours 无效: {sleep_hours!r}")

        for field in ("exercise_correct", "exercise_total", "estimate_minutes"):
            value = record.get(field)
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int) or value < 0
            ):
                issues.append(f"{prefix}{field} 应为非负整数，收到 {value!r}")
        correct = record.get("exercise_correct")
        total = record.get("exercise_total")
        if (
            isinstance(correct, int)
            and not isinstance(correct, bool)
            and isinstance(total, int)
            and not isinstance(total, bool)
            and correct > total
        ):
            issues.append(f"{prefix}exercise_correct 不能大于 exercise_total")

        must_status = record.get("must_status")
        if must_status is not None and (
            not isinstance(must_status, str) or must_status not in MUST_STATUS_OPTIONS
        ):
            issues.append(
                f"{prefix}must_status 值无效: {must_status!r}，应为 {MUST_STATUS_OPTIONS}"
            )

        task_mode = record.get("task_mode")
        if task_mode is not None and task_mode not in TASK_MODE_OPTIONS:
            issues.append(
                f"{prefix}task_mode 值无效: {task_mode!r}，应为 {TASK_MODE_OPTIONS}"
            )

        support_level = record.get("support_level")
        if support_level is not None and support_level not in SUPPORT_LEVEL_OPTIONS:
            issues.append(
                f"{prefix}support_level 值无效: {support_level!r}，应为 {SUPPORT_LEVEL_OPTIONS}"
            )

        _validate_optional_tags(record, "material_type", MATERIAL_OPTIONS, issues, prefix)
        _validate_optional_tags(record, "action_type", ACTION_OPTIONS, issues, prefix)

    for field in (
        "weekday",
        "created_at",
        "record_id",
        "content",
        "category",
        "plan_id",
        "stuck_point",
        "next_start",
        "v7_task_ref",
        "variance_reason",
        "status_done",
        "status_green",
        "status_blocked",
        "status_next",
        "status_must",
        "status_should",
        "status_could",
        "rest_reason",
        "notes",
        "duration_source",
    ):
        _validate_optional_text(record, field, issues, prefix)

    if issues:
        _log(f"数据校验警告: {'; '.join(issues)}")

    return issues


def _validate_records_for_save(records: list) -> None:
    """在获取写锁前完成不会改变状态的批量校验。"""
    if not isinstance(records, list):
        raise TypeError("records 必须为 list")
    issues: list[str] = []
    for i, record in enumerate(records):
        issues.extend(validate_record(record, i))
    if issues:
        message = "记录数据校验失败:\n" + "\n".join(issues)
        _log(message)
        raise ValueError(message)


def _save_all_while_locked(records: list) -> None:
    """写入已校验记录；调用者必须持有 ``_LOCK_FILE``。"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    atomic_write(
        DATA_FILE,
        json.dumps({"version": SUPPORTED_VERSION, "records": records}, ensure_ascii=False, indent=2),
    )
    _create_backup(DATA_FILE)
    _auto_update_summary()
    sync_daily_log(records)


def save_all(records: list):
    """覆写全部记录，并自动刷新派生摘要和每日学习日志。"""
    _validate_records_for_save(records)
    lock_token = _acquire_write_lock()
    try:
        _save_all_while_locked(records)
    finally:
        _release_write_lock(lock_token)


def add_record(
    record: dict,
    *,
    record_date: str | None = None,
    sync_status: bool = True,
):
    """追加一条记录，并可指定日期或跳过外部 STATUS.md 同步。"""
    now = datetime.datetime.now()
    if record_date is None:
        date_value = now.date()
    else:
        if not isinstance(record_date, str):
            raise ValueError("record_date 必须是 YYYY-MM-DD 字符串")
        try:
            date_value = datetime.date.fromisoformat(record_date)
        except ValueError as exc:
            raise ValueError("record_date 必须是 YYYY-MM-DD 日期") from exc

    r = record.copy()  # 不修改调用者传入的字典
    r["date"] = date_value.isoformat()
    r["weekday"] = WEEKDAY_CN[date_value.weekday()]
    r["created_at"] = now.strftime("%Y-%m-%d %H:%M:%S")
    # 读取、合并和写入必须处于同一把锁内。若先读取再调用 save_all，
    # 两个并发调用会各自保存同一份旧快照，导致其中一条记录丢失。
    lock_token = _acquire_write_lock()
    try:
        records = load_all()
        records.insert(0, r)  # 新记录插到最前面
        _validate_records_for_save(records)
        _save_all_while_locked(records)
    finally:
        _release_write_lock(lock_token)

    # 同步到 STATUS.md（失败不影响主流程）。
    if sync_status:
        _sync_status_md(r)


def write_marker():
    """写入标记文件，供 AI 下次检测"""
    now = datetime.datetime.now()
    marker = {
        "timestamp": now.strftime("%Y-%m-%d %H:%M:%S"),
        "date": now.strftime("%Y-%m-%d"),
        "source": "python_app",
        "status": "pending",
    }
    MARKER_FILE.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(MARKER_FILE, json.dumps(marker, ensure_ascii=False, indent=2))


def clear_marker():
    """删除标记文件（AI 读取后调用）"""
    try:
        if MARKER_FILE.exists():
            MARKER_FILE.unlink()
    except OSError as e:
        _log(f"清除标记文件失败: {e}")


def get_latest() -> dict | None:
    """获取最新一条记录"""
    records = load_all()
    return records[0] if records else None


def get_records_since(days: int = 7) -> list:
    """获取最近 N 天的记录"""
    records = load_all()
    cutoff = datetime.date.today() - datetime.timedelta(days=days)
    cutoff_str = cutoff.strftime("%Y-%m-%d")
    return [r for r in records if r.get("date", "") >= cutoff_str]


def count_records() -> int:
    """记录总数"""
    return len(load_all())



def _auto_update_summary():
    """每次写入后同进程刷新 summary.json"""
    try:
        from study_trace.analyze import build_summary
        build_summary()
    except KeyboardInterrupt:
        raise
    except SystemExit:
        pass  # 不拦截 SystemExit
    except BaseException as e:
        error_msg = f"summary refresh failed: {e}\n{traceback.format_exc()}"
        _log(error_msg)
        # 写入错误日志供后续排查
        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            ERROR_LOG_FILE.write_text(
                datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S") + "\n" + error_msg,
                encoding="utf-8"
            )
        except OSError as e2:
            _log(f"写入错误日志文件失败: {e2}")


_DAILY_LOG_GENERATED_MARKER = "<!-- study_trace: generated daily log -->"

_DAILY_LOG_HEADER = f"""# 每日学习日志

{_DAILY_LOG_GENERATED_MARKER}

> 此文件由 `data/study_log.json` 自动生成；主记录保存后会同步刷新。
> 最新记录在顶部，请通过学习记录界面修改内容。
"""


def _daily_log_text(value, fallback: str = "未记录") -> str:
    """将可选文本字段压缩为一行，避免用户输入破坏 Markdown 结构。"""
    if not isinstance(value, str):
        return fallback
    compact = " ".join(value.splitlines()).strip()
    return compact or fallback


def _daily_log_duration(value) -> str:
    if _is_finite_number(value) and value >= 0:
        return f"{float(value):g}h"
    return "未记录"


def _daily_log_blocks(value) -> str:
    if not isinstance(value, list) or not value:
        return "未记录"

    labels = []
    for block in value:
        if isinstance(block, int) and not isinstance(block, bool):
            labels.append(f"{BLOCK_NAMES.get(block, f'块{block}')} ☑")
    return " / ".join(labels) if labels else "未记录"


def _daily_log_sort_key(record: dict) -> tuple[str, str]:
    return (
        _daily_log_text(record.get("date"), ""),
        _daily_log_text(record.get("created_at"), ""),
    )


def _format_daily_log_record(record: dict) -> str:
    date = _daily_log_text(record.get("date"), "未记录日期")
    weekday = _daily_log_text(record.get("weekday"), "未知")
    lines = [f"## {date}（{weekday}）", ""]

    if record.get("type") == "rest":
        lines.extend(
            [
                f"- **休息日：** 原因：{_daily_log_text(record.get('rest_reason'))}",
                f"- **备注：** {_daily_log_text(record.get('notes'), '无')}",
            ]
        )
        return "\n".join(lines)

    lines.extend(
        [
            f"- **今日总学习时长：** {_daily_log_duration(record.get('duration_hours'))}",
            f"- **完成的学习块：** {_daily_log_blocks(record.get('blocks'))}",
            f"- **主要学习内容：** {_daily_log_text(record.get('content'))}",
            f"- **今天属于：** {_daily_log_text(record.get('category'))}",
            f"- **卡住的问题：** {_daily_log_text(record.get('stuck_point'), '无')}",
            f"- **今天的\"下次起点\"：** {_daily_log_text(record.get('next_start'))}",
            f"- **学习状态：** {_daily_log_text(record.get('status'))}",
        ]
    )

    done = _daily_log_text(record.get("status_done"), "")
    if done:
        lines.append(f"- **今日实际完成：** {done}")
    green = _daily_log_text(record.get("status_green"), "")
    if green:
        lines.append(f"- **可运行证据：** {green}")
    task_mode = record.get("task_mode")
    if task_mode:
        lines.append(f"- **任务模式：** {task_mode}")
    support_level = record.get("support_level")
    if support_level:
        lines.append(f"- **支持层级：** {support_level}")
    lines.append(f"- **备注：** {_daily_log_text(record.get('notes'), '无')}")
    return "\n".join(lines)


def _render_daily_log(records: list[dict]) -> str:
    entries = [
        _format_daily_log_record(record)
        for record in sorted(records, key=_daily_log_sort_key, reverse=True)
    ]
    body = "\n\n---\n\n".join(entries) if entries else "暂无学习记录。"
    return f"{_DAILY_LOG_HEADER}\n\n---\n\n{body}\n"


def _preserve_legacy_daily_log() -> None:
    """首次接管未标记的旧日志时，保留一份不被后续刷新覆盖的副本。"""
    if not DAILY_LOG_FILE.exists() or DAILY_LOG_LEGACY_FILE.exists():
        return

    existing = DAILY_LOG_FILE.read_text(encoding="utf-8")
    if _DAILY_LOG_GENERATED_MARKER in existing:
        return
    atomic_write(DAILY_LOG_LEGACY_FILE, existing)


def sync_daily_log(records: list[dict] | None = None) -> bool:
    """根据主记录原子刷新每日学习日志，失败不影响主记录保存。"""
    if records is None:
        records = load_all()

    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        _preserve_legacy_daily_log()
        atomic_write(DAILY_LOG_FILE, _render_daily_log(records))
    except Exception as error:
        _log(f"每日学习日志刷新失败（已忽略）: {error}")
        return False
    return True


def _sync_status_md(record: dict):
    """将记录中的 STATUS 相关字段同步到 STATUS.md 文件。

    映射规则：
    - content   → Done（今天实际完成了什么）
    - stuck_point → Blocked（卡住的问题）
    - next_start  → Next（下次起点）
    - status_green → Green（最后一个可运行版本）
    - status_must → Must（明日必做 → 写入明天日期条目）
    - status_should → Should（明日应做 → 写入明天日期条目）
    - status_could → Could（明日可选 → 写入明天日期条目）

    失败静默跳过，不影响主流程。
    """
    if record.get("type") != "study":
        return  # 休息日不同步

    try:
        from study_trace.status_md import (
            get_status_path, write_today_review, write_tomorrow_plan,
        )
    except ImportError:
        return

    status_path = get_status_path()
    if status_path is None:
        return  # STATUS.md 不可用，静默跳过

    try:
        # ── 今日收尾 ──
        # 优先使用 STATUS 专属字段，回退到 study_trace 通用字段
        done = record.get("status_done", "") or record.get("content", "")
        green = record.get("status_green", "")
        blocked = record.get("status_blocked", "") or record.get("stuck_point", "").strip()
        if blocked in ("无", "无记录", ""):
            blocked = "无"
        next_start = record.get("status_next", "") or record.get("next_start", "")

        if done or green or blocked or next_start:
            write_today_review(
                done=done,
                green=green,
                blocked=blocked,
                next_start=next_start,
                path=status_path,
                date_str=record.get("date"),
            )

        # ── 明日规划 ──
        must = record.get("status_must", "")
        should_val = record.get("status_should", "")
        could = record.get("status_could", "")

        if must or should_val or could:
            write_tomorrow_plan(
                must=must,
                should=should_val,
                could=could,
                path=status_path,
                base_date=record.get("date"),
            )
    except Exception as e:
        _log(f"STATUS.md 同步失败（已忽略）: {e}")
