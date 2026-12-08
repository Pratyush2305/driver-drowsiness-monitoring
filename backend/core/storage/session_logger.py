"""Event-based CSV session logging (paper Sec. 3.2.9).

Frame-by-frame logging at 30 fps would produce ~108,000 rows/hour, so only
state transitions are written to ``events.csv``. One summary row per session is
appended to ``session_logs.csv`` when the session ends.
"""
import csv
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

EVENT_FIELDS = ["wall_time", "session_id", "t", "event_type", "indicators", "ear", "mar", "d_head", "score"]
SUMMARY_FIELDS = [
    "session_id", "profile", "start", "end", "duration_s", "frames", "no_face_frames", "mean_fps",
    "warnings", "criticals", "alert_seconds", "alert_pct", "baseline_ear", "baseline_d",
]


class SessionLogger:
    def __init__(self, directory: str | Path, session_id: str):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.session_id = session_id
        self._lock = threading.Lock()

    @staticmethod
    def _append(path: Path, fields: list[str], row: dict[str, Any]) -> None:
        new_file = not path.exists() or path.stat().st_size == 0
        with open(path, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            if new_file:
                writer.writeheader()
            writer.writerow(row)

    def log_event(self, event: dict[str, Any]) -> None:
        row = {
            "wall_time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "session_id": self.session_id,
            "t": round(event["t"], 3),
            "event_type": event["kind"],
            "indicators": "+".join(event["indicators"]),
            "ear": _r(event.get("ear")),
            "mar": _r(event.get("mar")),
            "d_head": _r(event.get("d_head")),
            "score": event["score"],
        }
        with self._lock:
            self._append(self.dir / "events.csv", EVENT_FIELDS, row)

    def log_summary(self, summary: dict[str, Any]) -> None:
        with self._lock:
            self._append(self.dir / "session_logs.csv", SUMMARY_FIELDS, summary)


def _r(value: Any) -> Any:
    return "" if value is None else round(float(value), 4)


def read_events(path: str | Path) -> list[dict[str, Any]]:
    """Load events.csv rows (used by ``cli.py report``)."""
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))
