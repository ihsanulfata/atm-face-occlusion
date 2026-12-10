"""Ekstraksi ROI (mata dan hidung-mulut) dari landmark MediaPipe Face Landmarker.

Fungsi yang sama HARUS dipakai saat membuat dataset, melatih model, dan inferensi
agar tidak ada ketidaksesuaian data (train-serve skew).
"""
import numpy as np

# Indeks landmark (topologi Face Mesh, 478 titik). Verifikasi visual di demo_roi.py.
EYE_IDX = [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246,   # mata kanan subjek
           362, 382, 381, 380, 374, 373, 390, 249, 263, 466, 388, 387, 386, 385, 384, 398]  # mata kiri subjek
BROW_IDX = [70, 63, 105, 66, 107, 336, 296, 334, 293, 300]
LIPS_IDX = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 185, 40, 39, 37, 0, 267, 269, 270, 409]
NOSE_MOUTH_EXTRA = [1, 98, 327, 152, 197]     # ujung hidung, sayap hidung kiri/kanan, dagu, batang hidung
EYE_SIZE = (128, 64)    # (lebar, tinggi) masukan model mata: ROI pipih 2:1
MOUTH_SIZE = (96, 96)   # masukan model hidung-mulut
EYE_OUTER = (33, 263)                          # sudut luar mata
NOSE_TIP = 1


def to_xy(landmarks, idx, w, h):
    """Ambil titik (x, y) dalam piksel untuk daftar indeks."""
    return np.array([[landmarks[i].x * w, landmarks[i].y * h] for i in idx], dtype=np.float32)


def rect_box(points, aspect, scale, w, h):
    """Kotak berasio lebar:tinggi = aspect yang membungkus titik, diperbesar `scale`, dipotong ke gambar."""
    x0, y0 = points.min(axis=0)
    x1, y1 = points.max(axis=0)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    bw, bh = (x1 - x0) * scale, (y1 - y0) * scale
    if bw / max(bh, 1e-6) > aspect:
        bh = bw / aspect
    else:
        bw = bh * aspect
    return (int(max(0, cx - bw / 2)), int(max(0, cy - bh / 2)),
            int(min(w, cx + bw / 2)), int(min(h, cy + bh / 2)))


def square_box(points, scale, w, h):
    return rect_box(points, 1.0, scale, w, h)


def eye_box(landmarks, w, h, scale=1.25):
    """ROI mata: persegi panjang pipih 2:1 (kedua mata + alis), bukan persegi."""
    return rect_box(to_xy(landmarks, EYE_IDX + BROW_IDX, w, h), 2.0, scale, w, h)


def nose_mouth_box(landmarks, w, h, scale=1.25):
    return square_box(to_xy(landmarks, LIPS_IDX + NOSE_MOUTH_EXTRA, w, h), scale, w, h)


def face_bbox(landmarks, w, h):
    pts = np.array([[p.x * w, p.y * h] for p in landmarks], dtype=np.float32)
    x0, y0 = pts.min(axis=0)
    x1, y1 = pts.max(axis=0)
    return float(x0), float(y0), float(x1), float(y1)


def yaw_proxy(landmarks, w, h):
    """Perkiraan menoleh: 0 = menghadap kamera; mendekati +/-0,5 = menoleh jauh."""
    (xa, _), (xb, _) = to_xy(landmarks, EYE_OUTER, w, h)
    xn = landmarks[NOSE_TIP].x * w
    return float((xn - (xa + xb) / 2) / max(abs(xb - xa), 1e-6))


def crop(frame, box, size=MOUTH_SIZE):
    """Potong ROI lalu ubah ke `size` = (lebar, tinggi). Angka tunggal = persegi."""
    import cv2
    if isinstance(size, int):
        size = (size, size)
    x0, y0, x1, y1 = box
    if x1 - x0 < 8 or y1 - y0 < 8:
        return None
    return cv2.resize(frame[y0:y1, x0:x1], size, interpolation=cv2.INTER_AREA)
