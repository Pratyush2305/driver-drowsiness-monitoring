"""End-to-end drowsiness pipeline.

    frame -> CLAHE -> landmark provider -> EAR / MAR / d_head -> calibration
          -> temporal gates -> weighted score -> state-transition alerts -> log
"""
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np

from .detection.alerts import AlertEngine, AlertEvent
from .detection.calibration import Calibrator
from .detection.gating import TemporalGate
from .detection.scoring import LEVEL_ORDER, NORMAL, active_indicators, alert_level, fatigue_score
from .features.geometry import compute_features, overlay_points
from .storage.session_logger import SessionLogger
from .vision.landmarks import denormalize
from .vision.preprocessing import Preprocessor
from .vision.providers import LandmarkProvider

TIMELINE_COLUMNS = ["t", "ear", "mar", "d_head", "score", "level", "flags", "ear_th", "d_th", "face"]
FLAG_BITS = {"eye": 1, "head": 2, "yawn": 4}


@dataclass
class FrameResult:
    t: float
    face_detected: bool
    calibrating: bool
    calibration_progress: float
    ear: Optional[float] = None
    ear_left: Optional[float] = None
    ear_right: Optional[float] = None
    mar: Optional[float] = None
    d_head: Optional[float] = None
    ear_th: float = 0.0
    d_th: float = 0.0
    mar_th: float = 0.65
    flags: dict[str, bool] = field(default_factory=lambda: {"eye": False, "head": False, "yawn": False})
    score: int = 0
    level: str = NORMAL
    indicators: list[str] = field(default_factory=list)
    event: Optional[dict[str, Any]] = None
    points: Optional[dict[str, Any]] = None
    mesh: Optional[list[list[float]]] = None
    latency_ms: float = 0.0
    fps: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        d = dict(self.__dict__)
        for k in ("ear", "ear_left", "ear_right", "mar", "d_head", "ear_th", "d_th", "t", "latency_ms", "fps"):
            if d[k] is not None:
                d[k] = round(float(d[k]), 4)
        return d


class DrowsinessPipeline:
    def __init__(
        self,
        cfg: dict[str, Any],
        provider: Optional[LandmarkProvider] = None,
        session_id: str = "local",
        on_escalate=None,
    ):
        self.cfg = cfg
        self.session_id = session_id
        self.provider = provider
        self.pre = Preprocessor(cfg)
        self.calibrator = Calibrator(cfg["calibration"], cfg["thresholds"])
        g = cfg["gating"]
        self.gates = {
            "eye": TemporalGate(g["n_eye"], g["hold_s"], g["nominal_fps"]),
            "head": TemporalGate(g["n_droop"], g["hold_s"], g["nominal_fps"]),
            "yawn": TemporalGate(g["n_yawn"], g["hold_s"], g["nominal_fps"]),
        }
        self.alerts = AlertEngine(on_escalate=on_escalate)
        log_cfg = cfg.get("logging", {})
        self.logger = SessionLogger(log_cfg.get("dir", "logs"), session_id) if log_cfg.get("enabled") else None

        self.events: list[dict[str, Any]] = []
        self.timeline: deque = deque(maxlen=int(cfg["session"]["timeline_max_frames"]))
        self._t0: Optional[float] = None
        self._last_t: Optional[float] = None
        self._fps = 0.0
        self.stats = dict(frames=0, no_face_frames=0, warnings=0, criticals=0, alert_seconds=0.0, duration_s=0.0)
        self.wall_start = time.time()
        self.closed = False

    # ---- entry points -------------------------------------------------------
    def process_frame(self, frame_bgr: np.ndarray, t: Optional[float] = None, with_mesh: bool = False) -> FrameResult:
        """Run the full pipeline on one BGR frame."""
        if self.provider is None:
            raise RuntimeError("No landmark provider configured for this pipeline")
        started = time.perf_counter()
        if t is None:
            t = time.perf_counter()
        prepared = self.pre(frame_bgr)
        h, w = prepared.shape[:2]
        norm = self.provider.process(prepared)
        result = self.process_landmarks(norm, t, w, h, with_mesh=with_mesh)
        result.latency_ms = (time.perf_counter() - started) * 1000.0
        return result

    def process_landmarks(
        self, norm: Optional[np.ndarray], t: float, width: int, height: int, with_mesh: bool = False
    ) -> FrameResult:
        """Run everything after landmark extraction. ``norm`` is (468, 3) normalised or None."""
        if self._t0 is None:
            self._t0 = t
        rel_t = t - self._t0
        dt = 0.0 if self._last_t is None else max(0.0, t - self._last_t)
        self._last_t = t
        if dt > 0:
            inst = 1.0 / dt
            self._fps = inst if self._fps == 0 else 0.9 * self._fps + 0.1 * inst
        self.stats["frames"] += 1
        self.stats["duration_s"] = rel_t

        cal = self.calibrator
        thr = cal.result
        result = FrameResult(
            t=rel_t, face_detected=norm is not None, calibrating=not cal.done,
            calibration_progress=cal.progress(rel_t), ear_th=thr.ear_th, d_th=thr.d_th,
            mar_th=float(self.cfg["thresholds"]["mar_yawn"]), fps=self._fps,
        )

        if norm is None:
            self.stats["no_face_frames"] += 1
            self._record(result, dt)
            return result

        px = denormalize(norm, width, height)
        feats = compute_features(px, self.cfg["landmarks"])
        result.ear, result.ear_left, result.ear_right = feats["ear"], feats["ear_left"], feats["ear_right"]
        result.mar, result.d_head = feats["mar"], feats["d_head"]
        result.points = overlay_points(px, self.cfg["landmarks"], width, height)
        if with_mesh:
            result.mesh = [[round(float(x) / width, 4), round(float(y) / height, 4)] for x, y in px]

        was_calibrating = not cal.done
        thr = cal.update(rel_t, feats["ear"], feats["d_head"])
        result.calibrating = not cal.done
        result.calibration_progress = cal.progress(rel_t)
        result.ear_th, result.d_th = thr.ear_th, thr.d_th

        if result.calibrating:
            # Baseline is being learned: do not score the driver against a fallback threshold.
            self._record(result, dt)
            return result
        if was_calibrating:
            for gate in self.gates.values():
                gate.reset()

        raw = {
            "eye": feats["ear"] < thr.ear_th,
            "head": feats["d_head"] > thr.d_th,
            "yawn": feats["mar"] > result.mar_th,
        }
        flags = {name: self.gates[name].update(raw[name], rel_t) for name in raw}
        result.flags = flags
        result.score = fatigue_score(flags["eye"], flags["head"], flags["yawn"], self.cfg["scoring"]["weights"])
        result.level = alert_level(result.score, self.cfg["scoring"])
        result.indicators = active_indicators(flags["eye"], flags["head"], flags["yawn"])

        event = self.alerts.update(rel_t, result.level, result.score, result.indicators)
        if event is not None:
            result.event = self._register_event(event, result)
        self._record(result, dt)
        return result

    # ---- internals ----------------------------------------------------------
    def _register_event(self, event: AlertEvent, r: FrameResult) -> dict[str, Any]:
        record = {
            "t": round(event.t, 3), "kind": event.kind, "previous": event.previous, "level": event.level,
            "score": event.score, "indicators": event.indicators,
            "ear": r.ear, "mar": r.mar, "d_head": r.d_head,
        }
        self.events.append(record)
        if event.kind == "WARNING":
            self.stats["warnings"] += 1
        elif event.kind == "CRITICAL":
            self.stats["criticals"] += 1
        if self.logger:
            self.logger.log_event(record)
        return record

    def _record(self, r: FrameResult, dt: float) -> None:
        if r.level != NORMAL:
            self.stats["alert_seconds"] += dt
        flags = sum(bit for name, bit in FLAG_BITS.items() if r.flags.get(name))
        self.timeline.append([
            round(r.t, 3), _n(r.ear), _n(r.mar), _n(r.d_head), r.score, LEVEL_ORDER[r.level], flags,
            round(r.ear_th, 4), round(r.d_th, 2), int(r.face_detected),
        ])

    # ---- control / reporting ------------------------------------------------
    def recalibrate(self) -> None:
        self.calibrator.reset()
        for gate in self.gates.values():
            gate.reset()
        self.alerts.reset()

    def summary(self) -> dict[str, Any]:
        s = self.stats
        dur = max(s["duration_s"], 1e-9)
        res = self.calibrator.result
        return {
            "session_id": self.session_id,
            "profile": self.cfg.get("profile", "default"),
            "start": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(self.wall_start)),
            "end": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "duration_s": round(s["duration_s"], 2),
            "frames": s["frames"],
            "no_face_frames": s["no_face_frames"],
            "mean_fps": round(s["frames"] / dur, 2) if s["frames"] > 1 else 0.0,
            "warnings": s["warnings"],
            "criticals": s["criticals"],
            "alert_seconds": round(s["alert_seconds"], 2),
            "alert_pct": round(100.0 * s["alert_seconds"] / dur, 2),
            "baseline_ear": None if res.baseline_ear is None else round(res.baseline_ear, 4),
            "baseline_d": None if res.baseline_d is None else round(res.baseline_d, 2),
        }

    def thresholds(self) -> dict[str, Any]:
        t = self.calibrator.result
        return {"ear_th": round(t.ear_th, 4), "d_th": round(t.d_th, 2), "mar_th": self.cfg["thresholds"]["mar_yawn"],
                "calibrated": t.calibrated, "baseline_ear": t.baseline_ear, "baseline_d": t.baseline_d}

    def close(self) -> dict[str, Any]:
        """Finish the session: append the summary row and release the provider."""
        summary = self.summary()
        if not self.closed:
            self.closed = True
            if self.logger:
                self.logger.log_summary(summary)
            if self.provider:
                self.provider.close()
        return summary


def _n(v: Optional[float]) -> Optional[float]:
    return None if v is None else round(float(v), 4)
