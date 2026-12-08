"""Temporal gating with hysteresis (paper Sec. 3.3).

A flag becomes active only after its frame-level condition has held for
``n_required`` consecutive frames at the nominal frame rate (rejects blinks and
speech). The paper's frame counts assume ~30 fps, so they are converted to a
duration, ``(n_required - 1) / nominal_fps`` seconds, and measured on the
frame timestamps. At 30 fps this is exactly "N consecutive frames"; at 15 fps
(a typical browser stream) alert latency stays the same instead of doubling.

Once raised, a flag is held for at least ``hold_s`` seconds (hysteresis) so it
does not flicker while the driver hovers around a threshold.
"""
from dataclasses import dataclass, field
from typing import Optional

_EPS = 1e-6


@dataclass
class TemporalGate:
    n_required: int
    hold_s: float = 1.0
    nominal_fps: float = 30.0
    consecutive: int = 0
    active: bool = False
    _run_start: Optional[float] = field(default=None, repr=False)
    _hold_until: float = field(default=-1.0, repr=False)

    @property
    def min_duration_s(self) -> float:
        return max(self.n_required - 1, 0) / self.nominal_fps

    def update(self, condition: bool, t: float) -> bool:
        if condition:
            if self._run_start is None:
                self._run_start = t
            self.consecutive += 1
        else:
            self._run_start, self.consecutive = None, 0
        sustained = (
            condition
            and self.consecutive >= min(self.n_required, 2)
            and (t - self._run_start) >= self.min_duration_s - _EPS
        )
        if sustained and not self.active:
            self._hold_until = t + self.hold_s
        self.active = sustained or (self.active and t < self._hold_until)
        return self.active

    def reset(self) -> None:
        self.consecutive, self.active, self._run_start, self._hold_until = 0, False, None, -1.0
