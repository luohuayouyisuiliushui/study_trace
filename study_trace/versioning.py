"""Transport-neutral content versions for optimistic concurrency."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


class StateConflict(RuntimeError):
    """A mutation was based on a missing or stale resource version."""

    def __init__(self, current_etag: str):
        super().__init__("资源状态已变化，请刷新后重试")
        self.current_etag = current_etag


def resource_etag(*paths: Path | str) -> str:
    """Hash path identities and bytes without using timestamps."""
    digest = hashlib.sha256()
    normalized = sorted(Path(path).resolve(strict=False) for path in paths)
    for path in normalized:
        digest.update(str(path).casefold().encode("utf-8"))
        digest.update(b"\0")
        if path.is_file():
            digest.update(b"file\0")
            digest.update(path.read_bytes())
        else:
            digest.update(b"missing\0")
        digest.update(b"\0")
    return f'"sha256-{digest.hexdigest()}"'


def value_etag(value: Any) -> str:
    """Hash a JSON value using canonical object-key ordering."""
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return f'"sha256-{hashlib.sha256(encoded).hexdigest()}"'


def require_if_match(provided: str | None, current: str) -> None:
    """Reject absent, wildcard, weak, multiple, or stale mutation tokens."""
    if not provided or provided.strip() != current:
        raise StateConflict(current)
