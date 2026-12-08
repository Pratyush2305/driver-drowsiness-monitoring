"""EAR / MAR / head-droop maths (paper Eqs. 14, 17, 19)."""
import numpy as np
import pytest

from backend.core.features.geometry import bilateral_ear, compute_features, eye_aspect_ratio, head_droop, mouth_aspect_ratio
from backend.core.vision.landmarks import N_LANDMARKS, denormalize
from backend.core.vision.providers import SyntheticProvider


def _px():
    return np.zeros((N_LANDMARKS, 2))


def test_ear_matches_hand_calculation(cfg):
    px = _px()
    idx = cfg["landmarks"]["left_eye"]
    px[idx["p1"]], px[idx["p4"]] = (0, 0), (10, 0)
    px[idx["p2"]], px[idx["p6"]] = (3, -1.5), (3, 1.5)   # gap 3
    px[idx["p3"]], px[idx["p5"]] = (7, -1.5), (7, 1.5)   # gap 3
    assert eye_aspect_ratio(px, idx) == pytest.approx((3 + 3) / (2 * 10))


def test_ear_is_zero_when_eye_closed_and_safe_on_degenerate_width(cfg):
    px = _px()
    idx = cfg["landmarks"]["left_eye"]
    assert eye_aspect_ratio(px, idx) == 0.0  # all points coincide: no division by zero
    px[idx["p1"]], px[idx["p4"]] = (0, 0), (10, 0)
    assert eye_aspect_ratio(px, idx) == 0.0  # lids touching


def test_ear_is_scale_invariant(cfg):
    sp = SyntheticProvider()
    px = denormalize(sp.build(ear=0.28, mar=0.1, d_head=60), 640, 480)
    base = bilateral_ear(px, cfg["landmarks"])[2]
    assert bilateral_ear(px * 3.7, cfg["landmarks"])[2] == pytest.approx(base)


def test_mar_and_head_droop(cfg):
    px = _px()
    m = cfg["landmarks"]["mouth"]
    px[m["left"]], px[m["right"]] = (0, 0), (20, 0)
    px[m["upper"]], px[m["lower"]] = (10, -2.5), (10, 2.5)
    assert mouth_aspect_ratio(px, m) == pytest.approx(0.25)

    h = cfg["landmarks"]["head"]
    px[h["left_eye_inner"]], px[h["right_eye_inner"]] = (0, 100), (10, 110)
    px[h["nose_tip"]] = (5, 165)
    assert head_droop(px, h) == pytest.approx(60.0)   # 165 - mean(100, 110)


def test_synthetic_landmarks_round_trip_through_feature_extraction(cfg):
    sp = SyntheticProvider()
    px = denormalize(sp.build(ear=0.21, mar=0.55, d_head=81.0), 640, 480)
    f = compute_features(px, cfg["landmarks"])
    assert f["ear"] == pytest.approx(0.21, abs=1e-6)
    assert f["mar"] == pytest.approx(0.55, abs=1e-6)
    assert f["d_head"] == pytest.approx(81.0, abs=1e-6)


def test_denormalize_rejects_bad_shapes():
    with pytest.raises(ValueError):
        denormalize(np.zeros(5), 640, 480)
