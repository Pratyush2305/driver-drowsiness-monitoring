"""Landmark containers and coordinate recovery (paper Eq. 12)."""
import numpy as np

N_LANDMARKS = 468


def denormalize(norm: np.ndarray, width: int, height: int) -> np.ndarray:
    """Convert normalised (x, y, z) landmarks to pixel (x, y) coordinates.

    ``norm`` has shape (N, 2) or (N, 3). Only x and y are used by the system;
    z (relative depth) is ignored. Returns an (N, 2) float array.
    """
    arr = np.asarray(norm, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[1] < 2:
        raise ValueError("landmarks must have shape (N, 2) or (N, 3)")
    out = arr[:, :2].copy()
    out[:, 0] *= width
    out[:, 1] *= height
    return out


def normalize(px: np.ndarray, width: int, height: int) -> np.ndarray:
    """Inverse of :func:`denormalize` for (N, 2) pixel arrays."""
    out = np.asarray(px, dtype=np.float64)[:, :2].copy()
    out[:, 0] /= width
    out[:, 1] /= height
    return out


def bounding_box(px: np.ndarray) -> tuple[float, float, float, float]:
    """Axis-aligned face box (x0, y0, x1, y1) around the landmark cloud."""
    return (float(px[:, 0].min()), float(px[:, 1].min()), float(px[:, 0].max()), float(px[:, 1].max()))
