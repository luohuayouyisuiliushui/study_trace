"""Non-secret availability facts for external integrations."""

from __future__ import annotations

import os


def health() -> dict:
    return {
        "study_assistant": {
            "configured": bool(os.environ.get("STUDY_ASSISTANT_URL")),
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
    }
