"""Face-landmark providers.

A provider turns a BGR frame into 468 normalised (x, y, z) landmarks, or
``None`` when no face is found. Keeping this behind a tiny interface lets the
rest of the pipeline run (and be tested) without a camera or MediaPipe.

* ``MediaPipeProvider`` - legacy ``mp.solutions.face_mesh`` when available,
  otherwise the Tasks ``FaceLandmarker`` (needs ``FACE_LANDMARKER_MODEL``).
* ``SyntheticProvider`` - deterministic geometry used by the simulator/tests.
"""
import logging
import os
from typing import Any, Optional, Protocol

import cv2
import numpy as np

from .landmarks import N_LANDMARKS

logger = logging.getLogger("ddm.providers")


class ProviderUnavailable(RuntimeError):
    """Raised when a landmark backend cannot be created in this environment."""


class LandmarkProvider(Protocol):
    name: str

    def process(self, frame_bgr: np.ndarray) -> Optional[np.ndarray]: ...
    def close(self) -> None: ...


def mediapipe_status() -> dict[str, Any]:
    """Report which MediaPipe API (if any) is usable, without creating a model."""
    try:
        import mediapipe as mp
    except Exception as exc:  # pragma: no cover - depends on environment
        return {"available": False, "api": None, "detail": f"mediapipe not importable: {exc}"}
    if hasattr(mp, "solutions") and hasattr(mp.solutions, "face_mesh"):
        return {"available": True, "api": "solutions", "version": getattr(mp, "__version__", "?")}
    model = os.getenv("FACE_LANDMARKER_MODEL", "")
    if model and os.path.isfile(model):
        return {"available": True, "api": "tasks", "version": getattr(mp, "__version__", "?")}
    return {
        "available": False,
        "api": None,
        "version": getattr(mp, "__version__", "?"),
        "detail": "This MediaPipe build has no legacy FaceMesh; set FACE_LANDMARKER_MODEL to a face_landmarker.task file.",
    }


class MediaPipeProvider:
    name = "mediapipe"

    def __init__(self, cfg: dict[str, Any]):
        fm = cfg.get("face_mesh", {})
        try:
            import mediapipe as mp
        except Exception as exc:
            raise ProviderUnavailable(f"mediapipe is not installed: {exc}") from exc

        self._mesh = None
        self._landmarker = None
        self._mp = mp
        self._t_ms = 0

        if hasattr(mp, "solutions") and hasattr(mp.solutions, "face_mesh"):
            self.api = "solutions"
            self._mesh = mp.solutions.face_mesh.FaceMesh(
                static_image_mode=False,
                max_num_faces=int(fm.get("max_num_faces", 1)),
                refine_landmarks=bool(fm.get("refine_landmarks", False)),
                min_detection_confidence=float(fm.get("min_detection_confidence", 0.5)),
                min_tracking_confidence=float(fm.get("min_tracking_confidence", 0.5)),
            )
            return

        model_path = os.getenv("FACE_LANDMARKER_MODEL", "")
        if not model_path or not os.path.isfile(model_path):
            raise ProviderUnavailable(
                "This MediaPipe build has no legacy FaceMesh API. Set FACE_LANDMARKER_MODEL to the "
                "path of a face_landmarker.task file (see README) or install mediapipe<0.10.22."
            )
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision as mp_vision

        options = mp_vision.FaceLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=model_path),
            running_mode=mp_vision.RunningMode.VIDEO,
            num_faces=int(fm.get("max_num_faces", 1)),
            min_face_detection_confidence=float(fm.get("min_detection_confidence", 0.5)),
            min_tracking_confidence=float(fm.get("min_tracking_confidence", 0.5)),
        )
        self.api = "tasks"
        self._landmarker = mp_vision.FaceLandmarker.create_from_options(options)

    def process(self, frame_bgr: np.ndarray) -> Optional[np.ndarray]:
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        if self._mesh is not None:
            result = self._mesh.process(rgb)
            if not result.multi_face_landmarks:
                return None
            pts = result.multi_face_landmarks[0].landmark
        else:
            self._t_ms += 33  # monotonically increasing timestamp required by VIDEO mode
            image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
            result = self._landmarker.detect_for_video(image, self._t_ms)
            if not result.face_landmarks:
                return None
            pts = result.face_landmarks[0]
        arr = np.array([[p.x, p.y, p.z] for p in pts[:N_LANDMARKS]], dtype=np.float64)
        return arr if arr.shape[0] == N_LANDMARKS else None

    def close(self) -> None:
        if self._mesh is not None:
            self._mesh.close()
        if self._landmarker is not None:
            self._landmarker.close()


class SyntheticProvider:
    """Landmark source driven by explicit control values instead of pixels.

    ``set_pose`` places the 14 landmarks used by the system so that EAR, MAR
    and d_head take chosen values; remaining points are a deterministic scatter
    inside the face ellipse so full-mesh rendering still looks plausible.
    """

    name = "synthetic"

    def __init__(self, width: int = 640, height: int = 480, seed: int = 7):
        self.width, self.height = width, height
        rng = np.random.default_rng(seed)
        theta = rng.uniform(0, 2 * np.pi, N_LANDMARKS)
        radius = np.sqrt(rng.uniform(0, 1, N_LANDMARKS))
        self._scatter = np.stack([np.cos(theta) * radius, np.sin(theta) * radius], axis=1)
        self._pose = dict(ear=0.31, mar=0.12, d_head=62.0, roll_px=0.0)

    def set_pose(self, ear: float = 0.31, mar: float = 0.12, d_head: float = 62.0, roll_px: float = 0.0) -> None:
        self._pose = dict(ear=ear, mar=mar, d_head=d_head, roll_px=roll_px)

    def process(self, frame_bgr: Optional[np.ndarray] = None) -> Optional[np.ndarray]:
        return self.build(**self._pose)

    def build(self, ear: float, mar: float, d_head: float, roll_px: float = 0.0) -> np.ndarray:
        W, H = self.width, self.height
        cx, cy = W / 2, H / 2 - 20
        px = np.zeros((N_LANDMARKS, 2))
        px[:, 0] = cx + self._scatter[:, 0] * 95
        px[:, 1] = cy + 20 + self._scatter[:, 1] * 125

        eye_w, eye_y = 34.0, cy - 10.0
        v = ear * eye_w  # EAR = (|p2-p6| + |p3-p5|) / (2 |p1-p4|) with both gaps equal -> gap = EAR * width
        # Left eye (image-left): p1=33 outer, p4=133 inner
        for (p1, p2, p3, p4, p5, p6), x_out, x_in in (
            ((33, 159, 158, 133, 153, 145), cx - 70, cx - 36),
            ((263, 386, 385, 362, 380, 374), cx + 70, cx + 36),
        ):
            y = eye_y + roll_px * (1 if x_out < cx else -1)
            px[p1] = (x_out, y)
            px[p4] = (x_in, y)
            span = x_in - x_out
            px[p2] = (x_out + span * 0.35, y - v / 2)
            px[p3] = (x_out + span * 0.65, y - v / 2)
            px[p6] = (x_out + span * 0.35, y + v / 2)
            px[p5] = (x_out + span * 0.65, y + v / 2)
        mouth_y, mouth_w = cy + 85.0, 56.0
        px[78] = (cx - mouth_w / 2, mouth_y)
        px[308] = (cx + mouth_w / 2, mouth_y)
        px[13] = (cx, mouth_y - mar * mouth_w / 2)
        px[14] = (cx, mouth_y + mar * mouth_w / 2)

        inner_mid_y = (px[133][1] + px[362][1]) / 2
        px[1] = (cx, inner_mid_y + d_head)

        norm = np.zeros((N_LANDMARKS, 3))
        norm[:, 0] = px[:, 0] / W
        norm[:, 1] = px[:, 1] / H
        return norm

    def close(self) -> None:
        pass


def get_provider(kind: str, cfg: dict[str, Any]) -> LandmarkProvider:
    """Factory. ``kind`` is 'auto', 'mediapipe' or 'synthetic'."""
    kind = (kind or os.getenv("FACE_PROVIDER", "auto")).lower()
    if kind == "synthetic":
        return SyntheticProvider(width=int(cfg.get("frame_width", 640)))
    if kind in ("auto", "mediapipe"):
        return MediaPipeProvider(cfg)
    raise ValueError(f"Unknown face provider '{kind}'")
