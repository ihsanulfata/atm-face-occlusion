import sys
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import roi


def fake_landmarks(seed=0):
    rng = np.random.default_rng(seed)
    return [NS(x=(220 + rng.random() * 200) / 640, y=(110 + rng.random() * 260) / 480, z=0) for _ in range(478)]


def test_box_inside_frame():
    w, h = 640, 480
    for fn in (roi.eye_box, roi.nose_mouth_box):
        x0, y0, x1, y1 = fn(fake_landmarks(), w, h)
        assert 0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h


def strip_landmarks():
    """Semua titik berada pada pita lebar (0,30 x 0,10 dari frame) di tengah gambar."""
    rng = np.random.default_rng(1)
    return [NS(x=0.35 + rng.random() * 0.30, y=0.40 + rng.random() * 0.10, z=0) for _ in range(478)]


def test_eye_box_is_flat_2_to_1():
    x0, y0, x1, y1 = roi.eye_box(strip_landmarks(), 640, 480)
    assert abs((x1 - x0) / (y1 - y0) - 2.0) < 0.1


def test_crop_sizes():
    img = np.zeros((480, 640, 3), np.uint8)
    lm = strip_landmarks()
    ce = roi.crop(img, roi.eye_box(lm, 640, 480), roi.EYE_SIZE)
    cm = roi.crop(img, roi.nose_mouth_box(lm, 640, 480), roi.MOUTH_SIZE)
    assert ce.shape == (64, 128, 3)
    assert cm.shape == (96, 96, 3)


def test_degenerate_box_returns_none():
    edge = [NS(x=0.001, y=0.001, z=0) for _ in range(478)]
    assert roi.crop(np.zeros((480, 640, 3), np.uint8), roi.eye_box(edge, 640, 480)) is None
