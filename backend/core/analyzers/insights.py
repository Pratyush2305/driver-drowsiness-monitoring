"""Post-session analysis: alert episodes, trigger combinations and indicator shares."""
from collections import Counter
from typing import Any

from ..pipeline import FLAG_BITS, TIMELINE_COLUMNS

LEVELS = ["NORMAL", "WARNING", "CRITICAL"]


def alert_episodes(events: list[dict[str, Any]], session_end: float) -> list[dict[str, Any]]:
    """Group events into episodes (first escalation out of NORMAL until RECOVERED)."""
    episodes: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for ev in events:
        if ev["kind"] == "RECOVERED":
            if current:
                current["end"] = ev["t"]
                episodes.append(current)
                current = None
            continue
        if current is None:
            current = {"start": ev["t"], "end": None, "peak": ev["level"], "indicators": set(ev["indicators"])}
        else:
            if LEVELS.index(ev["level"]) > LEVELS.index(current["peak"]):
                current["peak"] = ev["level"]
            current["indicators"].update(ev["indicators"])
    if current:
        current["end"] = session_end
        current["open"] = True
        episodes.append(current)
    for ep in episodes:
        ep["duration_s"] = round(ep["end"] - ep["start"], 2)
        ep["indicators"] = sorted(ep["indicators"])
    return episodes


def analyze(summary: dict[str, Any], events: list[dict[str, Any]], timeline: list[list[Any]]) -> dict[str, Any]:
    col = {name: i for i, name in enumerate(TIMELINE_COLUMNS)}
    episodes = alert_episodes(events, summary.get("duration_s", 0.0))

    scored = [row for row in timeline if row[col["face"]]]
    n_scored = max(len(scored), 1)
    indicator_share = {
        name: round(100.0 * sum(1 for r in scored if r[col["flags"]] & bit) / n_scored, 2)
        for name, bit in FLAG_BITS.items()
    }
    level_share = {
        LEVELS[i]: round(100.0 * sum(1 for r in scored if r[col["level"]] == i) / n_scored, 2) for i in range(3)
    }
    combos = Counter("+".join(ev["indicators"]) or "none" for ev in events if ev["kind"] in ("WARNING", "CRITICAL"))
    peak_score = max((r[col["score"]] for r in timeline), default=0)

    starts = [ep["start"] for ep in episodes]
    gaps = [b - a for a, b in zip(starts, starts[1:])]
    notes: list[str] = []
    if not episodes:
        notes.append("No alert episodes: driver stayed within calibrated limits for the whole session.")
    else:
        if all(ep["indicators"] == ["EAR"] for ep in episodes):
            notes.append("Every episode was eye-closure only; head droop never confirmed it.")
        if any(ep["peak"] == "CRITICAL" for ep in episodes):
            notes.append("At least one CRITICAL episode: multiple indicators triggered together.")
    if summary.get("no_face_frames", 0) > 0.05 * max(summary.get("frames", 1), 1):
        notes.append("Face was missing in over 5% of frames; check camera position and lighting.")
    if indicator_share["yawn"] and not indicator_share["eye"]:
        notes.append("Yawning occurred without eye closure; with default weights this stays below WARNING.")

    return {
        "stats": {
            "episodes": len(episodes),
            "warnings": summary.get("warnings", 0),
            "criticals": summary.get("criticals", 0),
            "alert_seconds": summary.get("alert_seconds", 0.0),
            "alert_pct": summary.get("alert_pct", 0.0),
            "peak_score": peak_score,
            "longest_episode_s": max((ep["duration_s"] for ep in episodes), default=0.0),
            "mean_gap_s": round(sum(gaps) / len(gaps), 2) if gaps else None,
            "first_alert_s": starts[0] if starts else None,
        },
        "episodes": episodes,
        "trigger_combos": [{"combo": k, "count": v} for k, v in combos.most_common()],
        "indicator_share": indicator_share,
        "level_share": level_share,
        "notes": notes,
    }
