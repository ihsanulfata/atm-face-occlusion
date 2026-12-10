"""Pembangun data sintetis (frame + landmark palsu) untuk uji."""
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import roi
from src.heuristics import FACE_OVAL, LEFT_EYE, RIGHT_EYE

W, H = 640, 480
SKIN_BGR = (140, 172, 224)       # RGB (224,172,140)
CX, CY, AX, AY = 320, 240, 110, 150
EYES = {"R": (275, 200), "L": (365, 200)}


def landmarks():
    pts = {i: (CX, CY) for i in range(478)}
    n = len(FACE_OVAL)
    for j, idx in enumerate(FACE_OVAL):
        a = np.deg2rad(-90 + j * 360 / n)
        pts[idx] = (CX + AX * np.cos(a), CY + AY * np.sin(a))
    for idxs, key in ((RIGHT_EYE, "R"), (LEFT_EYE, "L")):
        ex, ey = EYES[key]
        for j, idx in enumerate(idxs):
            a = 2 * np.pi * j / len(idxs)
            pts[idx] = (ex + 20 * np.cos(a), ey + 8 * np.sin(a))
    for j, idx in enumerate(roi.BROW_IDX):
        pts[idx] = (250 + 14 * j, 182)
    for j, idx in enumerate(roi.LIPS_IDX):
        a = 2 * np.pi * j / len(roi.LIPS_IDX)
        pts[idx] = (320 + 32 * np.cos(a), 305 + 12 * np.sin(a))
    pts.update({1: (320, 262), 98: (305, 270), 327: (335, 270), 197: (320, 235)})
    return [NS(x=pts[i][0] / W, y=pts[i][1] / H, z=0) for i in range(478)]


def base_frame():
    f = np.full((H, W, 3), 90, np.uint8)
    cv2.ellipse(f, (CX, CY), (AX, AY), 0, 0, 360, SKIN_BGR, -1)
    for ex, ey in EYES.values():           # mata terbuka: sklera putih + iris gelap
        cv2.ellipse(f, (ex, ey), (20, 8), 0, 0, 360, (235, 235, 235), -1)
        cv2.circle(f, (ex, ey), 7, (30, 30, 30), -1)
    cv2.ellipse(f, (320, 305), (32, 12), 0, 0, 360, (100, 90, 190), -1)   # bibir
    return f


def sunglasses(f):
    rng = np.random.default_rng(0)
    for ex, ey in EYES.values():
        patch = np.clip(rng.normal(35, 3, (36, 56, 3)), 0, 255).astype(np.uint8)
        f[ey - 18:ey + 18, ex - 28:ex + 28] = patch
    return f


def mask(f, color=(200, 120, 40)):
    sub = np.zeros(f.shape[:2], np.uint8)
    cv2.ellipse(sub, (CX, CY), (AX, AY), 0, 0, 360, 255, -1)
    sub[:265, :] = 0
    f[sub > 0] = color
    return f


def balaclava(f):
    sub = np.zeros(f.shape[:2], np.uint8)
    cv2.ellipse(sub, (CX, CY), (AX, AY), 0, 0, 360, 255, -1)
    keep = f.copy()
    f[sub > 0] = (25, 25, 25)
    for ex, ey in EYES.values():            # celah mata tetap terlihat
        f[ey - 12:ey + 12, ex - 26:ex + 26] = keep[ey - 12:ey + 12, ex - 26:ex + 26]
    return f
