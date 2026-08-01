"""Own practice workspace mapping, output scope, and Green evidence rules."""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path


DEFAULT_WORK_ROOT = Path(os.environ.get("STUDY_WORK_ROOT", "C:/VMs/Shared/work"))
TEXT_SUFFIXES = {".md", ".txt", ".log"}


class WorkspaceError(ValueError):
    """A task path escapes the configured practice workspace."""


class PracticeWorkspace:
    """Map catalog paths to one allowlisted host workspace."""

    def __init__(self, root: Path | str | None = None) -> None:
        self.root = Path(root if root is not None else DEFAULT_WORK_ROOT).resolve()

    @staticmethod
    def _under(path: Path, root: Path, *, label: str) -> Path:
        resolved = path.resolve()
        try:
            resolved.relative_to(root)
        except ValueError as error:
            raise WorkspaceError(f"{label} 超出实践工作区: {resolved}") from error
        return resolved

    def task_dir(self, task: dict) -> Path:
        value = str(task.get("workdir") or "").strip().replace("\\", "/")
        if not value:
            raise WorkspaceError("任务缺少 workdir")
        if value == "~/work":
            candidate = self.root
        elif value.startswith("~/work/"):
            candidate = self.root / value[len("~/work/"):]
        else:
            raw = Path(value)
            candidate = raw if raw.is_absolute() else self.root / raw
        return self._under(candidate, self.root, label="任务目录")

    def ensure_task_dir(self, task: dict) -> Path:
        path = self.task_dir(task)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def task_relative_path(
        self,
        task: dict,
        value: Path | str,
        *,
        label: str = "任务文件",
    ) -> Path:
        """Resolve one relative task path while following symlinks fail-closed."""
        raw = Path(str(value).strip().replace("\\", "/"))
        if raw.is_absolute() or not raw.parts:
            raise WorkspaceError(f"{label}必须是任务目录内的相对路径: {raw}")
        task_dir = self.task_dir(task)
        candidate = self._under(task_dir / raw, task_dir, label=label)
        return self._under(candidate, self.root, label=label)

    def declared_output_path(self, task: dict, value: Path | str) -> Path:
        """Resolve an exact catalog-declared output path."""
        normalized = str(value).strip().replace("\\", "/")
        declared = {
            str(item).strip().replace("\\", "/")
            for item in task.get("outputs", [])
        }
        if normalized not in declared:
            raise WorkspaceError(f"文件不是当前任务声明的产物: {normalized}")
        return self.task_relative_path(task, normalized, label="产物")

    def output_paths(self, task: dict) -> list[Path]:
        return [
            self.task_relative_path(task, value, label="产物")
            for value in task.get("outputs", [])
        ]

    def is_green_path(self, path: Path | str) -> bool:
        try:
            relative = Path(path).resolve().relative_to(self.root)
        except ValueError:
            return False
        parents = {part.lower() for part in relative.parts[:-1]}
        return "evidence" in parents or "evidence" in relative.name.lower()

    def collect_outputs(self, task: dict) -> list[dict]:
        items: list[dict] = []
        for path in self.output_paths(task):
            exists = path.is_file()
            item = {
                "path": str(path),
                "exists": exists,
                "size": path.stat().st_size if exists else 0,
                "modified_at": (
                    dt.datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat()
                    if exists else None
                ),
                "green": exists and self.is_green_path(path),
            }
            if exists and (self.is_green_path(path) or path.suffix.lower() in TEXT_SUFFIXES):
                try:
                    with path.open("r", encoding="utf-8", errors="replace") as handle:
                        item["snippet"] = handle.read(4000)
                except OSError:
                    pass
            items.append(item)
        return items

    def validate_declared_evidence(
        self,
        task: dict,
        paths: list[str],
        *,
        checkpoint_id: str | None = None,
    ) -> list[str]:
        """Return normalized evidence paths only when each is an exact task output."""
        allowed = {path.resolve() for path in self.output_paths(task)}
        checkpoint = next(
            (
                item
                for item in task.get("checkpoints", [])
                if isinstance(item, dict) and item.get("id") == checkpoint_id
            ),
            None,
        )
        checkpoint_evidence = (
            str(checkpoint.get("evidence") or "").strip()
            if checkpoint else ""
        )
        if checkpoint_evidence:
            checkpoint_path = (self.task_dir(task) / checkpoint_evidence).resolve()
            if checkpoint_path not in allowed:
                raise WorkspaceError(
                    f"当前检查点声明的证据不在任务产物中: {checkpoint_path}"
                )
            allowed = {checkpoint_path}
        result: list[str] = []
        seen: set[Path] = set()
        for value in paths:
            candidate = Path(value).resolve()
            if candidate not in allowed:
                label = "当前检查点声明的证据" if checkpoint_evidence else "当前任务声明的产物"
                raise WorkspaceError(f"证据不是{label}: {candidate}")
            if candidate in seen:
                raise WorkspaceError(f"证据路径重复: {candidate}")
            seen.add(candidate)
            result.append(str(candidate))
        return result

    def nonempty_green_paths(self, paths: list[str]) -> list[Path]:
        result: list[Path] = []
        for value in paths:
            path = Path(value).resolve()
            if (
                self.is_green_path(path)
                and path.is_file()
                and path.stat().st_size > 0
            ):
                result.append(path)
        return result

    def has_nonempty_green(self, paths: list[str]) -> bool:
        return bool(self.nonempty_green_paths(paths))
