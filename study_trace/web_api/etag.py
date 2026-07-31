"""HTTP-facing exports for transport-neutral content versions."""

from __future__ import annotations

from study_trace.versioning import (
    StateConflict,
    require_if_match,
    resource_etag,
    value_etag,
)


__all__ = ["StateConflict", "require_if_match", "resource_etag", "value_etag"]
