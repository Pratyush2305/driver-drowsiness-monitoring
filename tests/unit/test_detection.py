"""Calibration, temporal gating, scoring and the alert engine."""
import pytest

from backend.core.detection.alerts import AlertEngine
from backend.core.detection.calibration import Calibrator
from backend.core.detection.gating import TemporalGate
from backend.core.detection.scoring import alert_level, fatigue_score


def feed(cal, seconds, fps, ear, d):
    for i in range(int(seconds * fps)):
        cal.update(i / fps, ear, d)


def test_calibration_derives_per_user_thresholds(cfg):
    cal = Calibrator(cfg["calibration"], cfg["thresholds"])
    feed(cal, 5.5, 30, 0.34, 58.0)
    t = cal.result
    assert cal.done and t.calibrated
    assert t.ear_th == pytest.approx(0.34 * 0.80)
    assert t.d_th == pytest.approx(58.0 + cfg["calibration"]["droop_delta_px"])


def test_small_eyes_get_a_lower_threshold_than_a_fixed_0_25(cfg):
    small = Calibrator(cfg["calibration"], cfg["thresholds"])
    feed(small, 5.5, 30, 0.26, 60.0)
    assert small.result.ear_th < 0.25   # a fixed 0.25 would sit above this driver's open-eye EAR


def test_blink_during_calibration_barely_moves_baseline(cfg):
    cal = Calibrator(cfg["calibration"], cfg["thresholds"])
    for i in range(int(5.5 * 30)):
        cal.update(i / 30, 0.05 if 60 <= i < 65 else 0.31, 60.0)   # one 5-frame blink
    assert cal.result.baseline_ear == pytest.approx(0.31, abs=0.01)


def test_calibration_waits_for_enough_face_frames(cfg):
    cal = Calibrator(cfg["calibration"], cfg["thresholds"])
    feed(cal, 5.5, 30, None, None)   # no face at all
    assert not cal.done and not cal.result.calibrated


def test_fallback_thresholds_before_calibration(cfg):
    cal = Calibrator(cfg["calibration"], cfg["thresholds"])
    assert cal.result.ear_th == cfg["thresholds"]["fallback_ear"]


def test_gate_rejects_blink_and_accepts_sustained_closure():
    gate = TemporalGate(n_required=15, hold_s=1.0)
    t = 0.0
    for _ in range(5):                       # 5-frame blink at 30 fps
        assert not gate.update(True, t); t += 1 / 30
    gate.update(False, t); t += 1 / 30
    states = []
    for _ in range(20):
        states.append(gate.update(True, t)); t += 1 / 30
    assert states.index(True) == 14          # raised exactly on the 15th consecutive frame


def test_gate_latency_is_frame_rate_independent():
    """15 frames at the nominal 30 fps == ~0.47 s, whatever the actual stream rate."""
    def first_active_time(fps):
        gate, t = TemporalGate(n_required=15, hold_s=1.0, nominal_fps=30.0), 0.0
        while not gate.update(True, t):
            t += 1 / fps
        return t
    assert first_active_time(30) == pytest.approx(14 / 30, abs=1e-3)
    assert first_active_time(15) == pytest.approx(14 / 30, abs=1 / 15)
    assert first_active_time(60) == pytest.approx(14 / 30, abs=1 / 60)


def test_gate_hysteresis_holds_flag_after_condition_clears():
    gate = TemporalGate(n_required=3, hold_s=1.0)
    t = 0.0
    for _ in range(3):
        gate.update(True, t); t += 0.1
    assert gate.active
    assert gate.update(False, t + 0.2)       # still inside the 1 s hold
    assert not gate.update(False, t + 1.5)   # hold expired


def test_scoring_thresholds_follow_eq_23(cfg):
    w, sc = cfg["scoring"]["weights"], cfg["scoring"]
    assert fatigue_score(True, True, False, w) == 4
    assert alert_level(0, sc) == "NORMAL"
    assert alert_level(fatigue_score(False, False, True, w), sc) == "NORMAL"   # yawn alone: S=1
    assert alert_level(fatigue_score(True, False, False, w), sc) == "WARNING"
    assert alert_level(fatigue_score(True, True, True, w), sc) == "CRITICAL"


def test_alert_engine_fires_only_on_escalation():
    fired = []
    eng = AlertEngine(on_escalate=fired.append)
    assert eng.update(1, "NORMAL", 0, []) is None
    assert eng.update(2, "WARNING", 2, ["EAR"]).kind == "WARNING"
    assert eng.update(3, "WARNING", 3, ["EAR", "YAWN"]) is None       # sustained: no repeat
    assert eng.update(4, "CRITICAL", 4, ["EAR", "HEAD"]).kind == "CRITICAL"
    assert eng.update(5, "WARNING", 2, ["HEAD"]).kind == "DEESCALATED"
    assert eng.update(6, "NORMAL", 0, []).kind == "RECOVERED"
    assert fired == ["WARNING", "CRITICAL"]                           # audio only on L_t > L_{t-1}
