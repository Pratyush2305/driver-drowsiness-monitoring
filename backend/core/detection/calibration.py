"""Adaptive per-session calibration (paper Sec. 3.2.6, Eqs. 21-22).

During the first T_cal seconds the driver's own alert-state EAR and d_head are
sampled. Thresholds then become::

    EAR_th = mean(E) * 0.80
    d_th   = mean(D) + delta        (delta in [5, 10] px)

Only frames with a detected face are sampled. A small fraction of the lowest
EAR samples is trimmed before averaging so a natural blink during the window
does not drag the baseline down (a documented hardening of the paper's plain
mean; set ``trim_fraction`` to 0 to reproduce Eq. 21 exactly).
"""
from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np


@dataclass
class Thresholds:
    ear_th: float
    d_th: float
    baseline_ear: Optional[float] = None
    baseline_d: Optional[float] = None
    calibrated: bool = False


@dataclass
class Calibrator:
    cfg: dict[str, Any]
    thresholds_cfg: dict[str, Any]
    _t0: Optional[float] = None
    _ear: list[float] = field(default_factory=list)
    _d: list[float] = field(default_factory=list)
    done: bool = False
    result: Optional[Thresholds] = None

    def __post_init__(self) -> None:
        self.duration = float(self.cfg.get("duration_s", 5.0))
        self.ear_factor = float(self.cfg.get("ear_factor", 0.80))
        self.delta = float(self.cfg.get("droop_delta_px", 7.5))
        self.trim = float(self.cfg.get("trim_fraction", 0.10))
        self.min_samples = int(self.cfg.get("min_samples", 30))
        self.result = self.fallback()

    def fallback(self) -> Thresholds:
        """Fixed thresholds used until calibration completes."""
        return Thresholds(
            ear_th=float(self.thresholds_cfg.get("fallback_ear", 0.22)),
            d_th=float(self.thresholds_cfg.get("fallback_droop_px", 70.0)),
        )

    def reset(self) -> None:
        self._t0, self._ear, self._d, self.done = None, [], [], False
        self.result = self.fallback()

    def progress(self, t: float) -> float:
        if self.done:
            return 1.0
        if self._t0 is None:
            return 0.0
        return float(min(1.0, (t - self._t0) / self.duration))

    def update(self, t: float, ear: Optional[float], d_head: Optional[float]) -> Thresholds:
        """Feed one frame. ``ear``/``d_head`` are None when no face was found."""
        if self.done:
            return self.result
        if self._t0 is None:
            self._t0 = t
        if ear is not None and d_head is not None:
            self._ear.append(float(ear))
            self._d.append(float(d_head))
        if t - self._t0 >= self.duration:
            self._finish()
        return self.result

    def _finish(self) -> None:
        if len(self._ear) < self.min_samples:
            # Not enough face time: keep collecting rather than lock in a bad baseline.
            self._t0 = None
            self._ear.clear()
            self._d.clear()
            return
        ear = np.sort(np.asarray(self._ear))
        k = int(len(ear) * self.trim)
        ear_kept = ear[k:] if k else ear
        mu_e, mu_d = float(np.mean(ear_kept)), float(np.mean(self._d))
        self.result = Thresholds(
            ear_th=mu_e * self.ear_factor,
            d_th=mu_d + self.delta,
            baseline_ear=mu_e,
            baseline_d=mu_d,
            calibrated=True,
        )
        self.done = True
