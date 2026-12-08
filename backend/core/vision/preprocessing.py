"""CLAHE preprocessing (paper Sec. 3.2.2, Eq. 13).

The BGR frame is converted to YCrCb and CLAHE is applied to the luminance
channel only, so colour is untouched while local contrast is restored in
dim scenes.
"""
from typing import Any

import cv2
import numpy as np


class Preprocessor:
    def __init__(self, cfg: dict[str, Any]):
        pre = cfg.get("preprocessing", {})
        self.enabled = bool(pre.get("clahe", True))
        self.target_width = int(cfg.get("frame_width", 640))
        grid = tuple(int(v) for v in pre.get("tile_grid", [8, 8]))
        self._clahe = cv2.createCLAHE(clipLimit=float(pre.get("clip_limit", 2.0)), tileGridSize=grid)

    def resize(self, frame_bgr: np.ndarray) -> np.ndarray:
        """Downscale wide frames so pixel-based thresholds stay comparable across cameras."""
        h, w = frame_bgr.shape[:2]
        if w <= self.target_width:
            return frame_bgr
        scale = self.target_width / w
        return cv2.resize(frame_bgr, (self.target_width, int(round(h * scale))), interpolation=cv2.INTER_AREA)

    def enhance(self, frame_bgr: np.ndarray) -> np.ndarray:
        """Return the CLAHE-enhanced frame (Y_enh = CLAHE(Y; l, g))."""
        if not self.enabled:
            return frame_bgr
        ycrcb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2YCrCb)
        ycrcb[:, :, 0] = self._clahe.apply(ycrcb[:, :, 0])
        return cv2.cvtColor(ycrcb, cv2.COLOR_YCrCb2BGR)

    def __call__(self, frame_bgr: np.ndarray) -> np.ndarray:
        return self.enhance(self.resize(frame_bgr))
