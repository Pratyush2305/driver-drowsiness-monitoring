"""State-transition alert engine (paper Sec. 3.2.8).

An escalation event fires only when ``L_t > L_{t-1}`` so a sustained condition
beeps once instead of saturating the driver. De-escalations are reported as
``DEESCALATED`` (CRITICAL -> WARNING) or ``RECOVERED`` (back to NORMAL) so alert
durations can be reconstructed from the log without double-counting warnings.
"""
from dataclasses import dataclass
from typing import Callable, Optional

from .scoring import LEVEL_ORDER, NORMAL


@dataclass
class AlertEvent:
    t: float
    kind: str            # WARNING | CRITICAL (escalations) | DEESCALATED | RECOVERED
    previous: str
    level: str
    score: int
    indicators: list[str]


class AlertEngine:
    def __init__(self, on_escalate: Optional[Callable[[str], None]] = None):
        self.level = NORMAL
        self._on_escalate = on_escalate

    def reset(self) -> None:
        self.level = NORMAL

    def update(self, t: float, level: str, score: int, indicators: list[str]) -> Optional[AlertEvent]:
        previous = self.level
        if level == previous:
            return None
        self.level = level
        escalated = LEVEL_ORDER[level] > LEVEL_ORDER[previous]
        if escalated and self._on_escalate:
            self._on_escalate(level)
        kind = level if escalated else ("RECOVERED" if level == NORMAL else "DEESCALATED")
        return AlertEvent(t=t, kind=kind, previous=previous, level=level, score=score, indicators=indicators)
