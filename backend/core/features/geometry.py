"""Geometric drowsiness indicators: EAR, MAR and head droop (paper Sec. 3.2.3-3.2.5)."""
from typing import Any

import numpy as np


def _dist(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(a - b))


def eye_aspect_ratio(px: np.ndarray, idx: dict[str, int]) -> float:
    """EAR = (|p2-p6| + |p3-p5|) / (2 |p1-p4|)   (Eq. 14)."""
    p = {k: px[i] for k, i in idx.items()}
    horizontal = _dist(p["p1"], p["p4"])
    if horizontal < 1e-6:
        return 0.0
    return (_dist(p["p2"], p["p6"]) + _dist(p["p3"], p["p5"])) / (2.0 * horizontal)


def bilateral_ear(px: np.ndarray, lm_cfg: dict[str, Any]) -> tuple[float, float, float]:
    """Return (EAR_left, EAR_right, EAR_bil) per Eq. 15."""
    left = eye_aspect_ratio(px, lm_cfg["left_eye"])
    right = eye_aspect_ratio(px, lm_cfg["right_eye"])
    return left, right, (left + right) / 2.0


def mouth_aspect_ratio(px: np.ndarray, idx: dict[str, int]) -> float:
    """MAR = |p_u - p_l| / |p_L - p_R|   (Eq. 17)."""
    width = _dist(px[idx["left"]], px[idx["right"]])
    if width < 1e-6:
        return 0.0
    return _dist(px[idx["upper"]], px[idx["lower"]]) / width


def head_droop(px: np.ndarray, idx: dict[str, int]) -> float:
    """d_head = y_nose - (y_eL + y_eR) / 2   (Eq. 19), in pixels.

    Image y grows downward, so a larger value means the head is dropping forward.
    """
    y_nose = px[idx["nose_tip"]][1]
    y_eyes = (px[idx["left_eye_inner"]][1] + px[idx["right_eye_inner"]][1]) / 2.0
    return float(y_nose - y_eyes)


def compute_features(px: np.ndarray, lm_cfg: dict[str, Any]) -> dict[str, float]:
    """Compute all per-frame indicators from (468, 2) pixel landmarks."""
    ear_l, ear_r, ear = bilateral_ear(px, lm_cfg)
    return {
        "ear_left": ear_l,
        "ear_right": ear_r,
        "ear": ear,
        "mar": mouth_aspect_ratio(px, lm_cfg["mouth"]),
        "d_head": head_droop(px, lm_cfg["head"]),
    }


def overlay_points(px: np.ndarray, lm_cfg: dict[str, Any], width: int, height: int) -> dict[str, Any]:
    """Normalised key points for UI overlays (eye contours, mouth, nose)."""
    def n(i: int) -> list[float]:
        return [round(float(px[i][0]) / width, 4), round(float(px[i][1]) / height, 4)]

    def eye(idx: dict[str, int]) -> list[list[float]]:
        return [n(idx[k]) for k in ("p1", "p2", "p3", "p4", "p5", "p6")]

    m, h = lm_cfg["mouth"], lm_cfg["head"]
    return {
        "left_eye": eye(lm_cfg["left_eye"]),
        "right_eye": eye(lm_cfg["right_eye"]),
        "mouth": [n(m["left"]), n(m["upper"]), n(m["right"]), n(m["lower"])],
        "nose": n(h["nose_tip"]),
        "box": [round(float(px[:, 0].min()) / width, 4), round(float(px[:, 1].min()) / height, 4),
                round(float(px[:, 0].max()) / width, 4), round(float(px[:, 1].max()) / height, 4)],
    }
