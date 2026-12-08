"""CLAHE preprocessing and provider factory."""
import numpy as np
import pytest

from backend.core.vision.preprocessing import Preprocessor
from backend.core.vision.providers import SyntheticProvider, get_provider, mediapipe_status


def _dim_frame():
    rng = np.random.default_rng(0)
    return np.clip(rng.normal(25, 6, (480, 640, 3)), 0, 255).astype(np.uint8)


def test_clahe_raises_contrast_of_a_dark_frame(cfg):
    frame = _dim_frame()
    out = Preprocessor(cfg).enhance(frame)
    assert out.shape == frame.shape and out.std() > frame.std()


def test_clahe_can_be_disabled(cfg):
    cfg["preprocessing"]["clahe"] = False
    frame = _dim_frame()
    assert np.array_equal(Preprocessor(cfg).enhance(frame), frame)


def test_wide_frames_are_downscaled_to_target_width(cfg):
    big = np.zeros((1080, 1920, 3), dtype=np.uint8)
    out = Preprocessor(cfg)(big)
    assert out.shape[1] == cfg["frame_width"] and out.shape[0] == 360


def test_provider_factory(cfg):
    assert isinstance(get_provider("synthetic", cfg), SyntheticProvider)
    with pytest.raises(ValueError):
        get_provider("nope", cfg)
    assert "available" in mediapipe_status()
