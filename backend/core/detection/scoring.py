"""Multi-indicator fatigue score and alert levels (paper Sec. 3.2.7, Eq. 23).

    S = 2*[eye] + 2*[head] + 1*[yawn]
    S >= warning_score  -> WARNING   (default 2)
    S >= critical_score -> CRITICAL  (default 4)
"""
from typing import Any

NORMAL, WARNING, CRITICAL = "NORMAL", "WARNING", "CRITICAL"
LEVEL_ORDER = {NORMAL: 0, WARNING: 1, CRITICAL: 2}


def fatigue_score(eye: bool, head: bool, yawn: bool, weights: dict[str, int]) -> int:
    return weights["eye"] * int(eye) + weights["head"] * int(head) + weights["yawn"] * int(yawn)


def alert_level(score: int, scoring_cfg: dict[str, Any]) -> str:
    if score >= scoring_cfg["critical_score"]:
        return CRITICAL
    if score >= scoring_cfg["warning_score"]:
        return WARNING
    return NORMAL


def active_indicators(eye: bool, head: bool, yawn: bool) -> list[str]:
    return [name for name, on in (("EAR", eye), ("HEAD", head), ("YAWN", yawn)) if on]
