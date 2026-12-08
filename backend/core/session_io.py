"""Session export format shared by the API and the CLI."""
from typing import Any

from .pipeline import TIMELINE_COLUMNS

EXPORT_FORMAT = "ddm-session"


def build_export(
    session_id: str, source: str, cfg: dict[str, Any], summary: dict[str, Any], thresholds: dict[str, Any],
    events: list[dict[str, Any]], rows: list[list[Any]],
) -> dict[str, Any]:
    return {
        "format": EXPORT_FORMAT, "version": 1, "id": session_id, "source": source,
        "profile": cfg.get("profile", "default"), "summary": summary, "thresholds": thresholds,
        "config": cfg, "events": events, "timeline": {"columns": TIMELINE_COLUMNS, "rows": rows},
    }
