"""Non-secret availability facts for external integrations."""

from __future__ import annotations

import os


def health(*, recent_service_errors: list[dict] | None = None) -> dict:
    return {
        "study_assistant": {
            "configured": bool(os.environ.get("STUDY_ASSISTANT_API_URL")),
        },
        "ai": {
            "configured": bool(
                os.environ.get("STUDY_TRACE_AI_API_KEY")
                or os.environ.get("OPENAI_API_KEY")
            ),
        },
        "joplin": {
            "configured": bool(os.environ.get("JOPLIN_TOKEN")),
        },
        "diagnostics": {
            "recent_service_errors": recent_service_errors or [],
        },
    }
