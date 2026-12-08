"""Scripted drowsiness scenarios driven through the real pipeline (no camera needed).

Used by ``cli.py simulate``, the ``/api/simulate`` endpoint, the UI's demo mode
and the test-suite. Signals follow the story of Table V in the paper: alert
driver -> yawn -> drooping eyes -> eyes closed with head drop -> recovery.
"""
from typing import Any

import numpy as np

from .pipeline import DrowsinessPipeline
from .vision.providers import SyntheticProvider

SCENARIOS = ("default", "alert")

# (time_s, value) keyframes, linearly interpolated.
_DROWSY = {
    "ear": [(0, .31), (26, .31), (36, .12), (40, .14), (42, .08), (52, .08), (55, .31), (60, .31)],
    "mar": [(0, .12), (14, .12), (15.5, .75), (18, .75), (19.5, .12), (33, .12), (34, .72), (36.5, .72), (38, .15), (60, .15)],
    "d_head": [(0, 62), (40, 62), (46, 95), (52, 95), (55, 62), (60, 62)],
}
_ALERT = {"ear": [(0, .31), (60, .31)], "mar": [(0, .12), (60, .12)], "d_head": [(0, 62), (60, 62)]}


def _curve(frames: list[tuple[float, float]], t: np.ndarray, duration: float) -> np.ndarray:
    xs, ys = zip(*frames)
    scale = duration / 60.0
    return np.interp(t, np.array(xs) * scale, ys)


def generate_signals(duration_s: float, fps: float, seed: int, scenario: str) -> dict[str, np.ndarray]:
    if scenario not in SCENARIOS:
        raise ValueError(f"Unknown scenario '{scenario}'. Choose from {SCENARIOS}")
    rng = np.random.default_rng(seed)
    n = int(duration_s * fps)
    t = np.arange(n) / fps
    spec = _DROWSY if scenario == "default" else _ALERT
    ear = _curve(spec["ear"], t, duration_s)
    mar = _curve(spec["mar"], t, duration_s)
    d = _curve(spec["d_head"], t, duration_s)

    # Natural blinks: ~0.17 s dips every 3-4.5 s (suppressed while the eyes are already closed).
    blink_t = 1.8
    while blink_t < duration_s:
        idx = (t >= blink_t) & (t < blink_t + 0.17)
        if idx.any():
            shape = np.sin(np.linspace(0, np.pi, idx.sum()))
            ear[idx] = ear[idx] * (1 - 0.8 * shape * (ear[idx] > 0.2))
        blink_t += rng.uniform(3.0, 4.5)

    ear = np.clip(ear + rng.normal(0, 0.006, n), 0.02, 0.45)
    mar = np.clip(mar + rng.normal(0, 0.008, n), 0.02, 1.2)
    d = d + rng.normal(0, 0.8, n)
    return {"t": t, "ear": ear, "mar": mar, "d_head": d}


def run_simulation(
    cfg: dict[str, Any],
    duration_s: float = 60.0,
    fps: float = 30.0,
    seed: int = 7,
    scenario: str = "default",
    session_id: str = "sim",
) -> DrowsinessPipeline:
    """Drive a fresh pipeline with a scripted scenario and return it (already populated)."""
    sig = generate_signals(duration_s, fps, seed, scenario)
    provider = SyntheticProvider(width=int(cfg.get("frame_width", 640)))
    pipe = DrowsinessPipeline(cfg, provider=provider, session_id=session_id)
    w, h = provider.width, provider.height
    for i in range(len(sig["t"])):
        norm = provider.build(ear=sig["ear"][i], mar=sig["mar"][i], d_head=sig["d_head"][i])
        pipe.process_landmarks(norm, float(sig["t"][i]), w, h)
    return pipe
