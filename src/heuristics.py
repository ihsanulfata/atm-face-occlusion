"""Detektor SEMENTARA berbasis aturan (baseline heuristik) untuk tiga area penutup wajah.

Tujuannya menguji alur peringatan sebelum CNN dilatih (Langkah 3). Akurasinya terbatas:
bergantung pencahayaan, warna kulit, rambut/jenggot, dan warna penutup. Semua ambang
adalah titik awal yang harus disetel dengan data nyata (lihat baris debug di layar).

Area dan fiturnya:
  mata  : kacamata hitam -> variasi kecerahan (CV = std/mean) di kotak mata RENDAH
          (mata terbuka punya sklera putih + iris gelap = kontras tinggi).
  mulut : masker/penutup bawah -> proporsi piksel berwarna kulit di ROI hidung-mulut RENDAH.
  atas  : kupluk ninja/helm/penutup dahi-pipi -> proporsi piksel kulit di wajah bagian atas
          (di dalam oval wajah, di atas ujung hidung, tanpa kotak mata) RENDAH.
"""
import json
from pathlib import Path

import cv2
import numpy as np

from . import roi

FACE_OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378,
             400, 377, 152, 148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21,
             54, 103, 67, 109]
RIGHT_EYE = roi.EYE_IDX[:16]
LEFT_EYE = roi.EYE_IDX[16:]
TAU = 0.5  # skor >= TAU dianggap 'tertutup'


def ramp(x, zero_at, one_at):
    """Skala linear: x = zero_at -> 0 dan x = one_at -> 1, dipotong ke [0, 1]."""
    return float(np.clip((x - zero_at) / (one_at - zero_at), 0.0, 1.0))


class OcclusionHeuristics:
    def __init__(self, calib_path="models/calibration.json"):
        self.cr, self.cb = (133, 173), (77, 127)   # rentang kulit umum di ruang YCrCb
        self.calibrated = False
        self.calib_path = Path(calib_path)
        self._load()

    # ---------- kalibrasi warna kulit ----------
    def _load(self):
        try:
            d = json.loads(self.calib_path.read_text())
            self.cr, self.cb = tuple(d["cr"]), tuple(d["cb"])
            self.calibrated = True
        except (OSError, ValueError, KeyError):
            pass

    def calibrate(self, frame, lm, w, h):
        """Sesuaikan rentang warna kulit dengan wajah polos saat ini. True bila berhasil."""
        up = self._upper_region(lm, w, h)
        if up is None:
            return False
        (x0, y0, x1, y1), inside = up
        ycrcb = cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2YCrCb)
        px = ycrcb[inside]
        if len(px) < 200:
            return False
        cr, cb = float(np.median(px[:, 1])), float(np.median(px[:, 2]))
        self.cr = (max(0, int(cr - 15)), min(255, int(cr + 15)))
        self.cb = (max(0, int(cb - 15)), min(255, int(cb + 15)))
        self.calibrated = True
        self.calib_path.parent.mkdir(parents=True, exist_ok=True)
        self.calib_path.write_text(json.dumps({"cr": self.cr, "cb": self.cb}))
        return True

    def reset_calibration(self):
        self.cr, self.cb, self.calibrated = (133, 173), (77, 127), False
        try:
            self.calib_path.unlink()
        except OSError:
            pass

    # ---------- fitur ----------
    def _skin(self, ycrcb):
        y, cr, cb = ycrcb[..., 0], ycrcb[..., 1], ycrcb[..., 2]
        return (cr >= self.cr[0]) & (cr <= self.cr[1]) & (cb >= self.cb[0]) & (cb <= self.cb[1]) & (y > 40)

    def _eye_cv(self, gray, lm, w, h):
        cvs = []
        for idx in (RIGHT_EYE, LEFT_EYE):
            p = roi.to_xy(lm, idx, w, h)
            x0, y0 = np.maximum(np.floor(p.min(axis=0)).astype(int), 0)
            x1, y1 = np.ceil(p.max(axis=0)).astype(int)
            patch = gray[y0:y1, x0:x1]
            if patch.size >= 20:
                cvs.append(float(patch.std() / max(float(patch.mean()), 1.0)))
        return float(np.mean(cvs)) if cvs else None

    def _upper_region(self, lm, w, h):
        """Piksel wajah bagian atas: dalam oval, di atas ujung hidung, tanpa kotak mata."""
        pts = roi.to_xy(lm, FACE_OVAL, w, h)
        x0, y0 = np.maximum(np.floor(pts.min(axis=0)).astype(int), 0)
        x1, y1 = np.ceil(pts.max(axis=0)).astype(int)
        x1, y1 = min(x1, w), min(y1, h)
        if x1 - x0 < 20 or y1 - y0 < 20:
            return None
        mask = np.zeros((y1 - y0, x1 - x0), np.uint8)
        cv2.fillPoly(mask, [np.round(pts - [x0, y0]).astype(np.int32)], 255)
        mask[max(int(lm[roi.NOSE_TIP].y * h) - y0, 0):, :] = 0
        for idx in (RIGHT_EYE, LEFT_EYE):
            ep = roi.to_xy(lm, idx, w, h)
            ex0, ey0 = np.maximum((ep.min(axis=0) - [x0, y0] - 6).astype(int), 0)
            ex1, ey1 = np.maximum((ep.max(axis=0) - [x0, y0] + 6).astype(int), 0)
            mask[ey0:ey1, ex0:ex1] = 0
        return (x0, y0, x1, y1), mask > 0

    def analyze(self, frame, lm, w, h):
        """Kembalikan skor dan bendera per area, plus fitur mentah untuk debug."""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        ycrcb = cv2.cvtColor(frame, cv2.COLOR_BGR2YCrCb)

        eye_cv = self._eye_cv(gray, lm, w, h)
        p_mata = 0.0 if eye_cv is None else ramp(eye_cv, 0.30, 0.15)

        x0, y0, x1, y1 = roi.nose_mouth_box(lm, w, h)
        mx, my = int((x1 - x0) * 0.15), int((y1 - y0) * 0.15)
        patch = ycrcb[y0 + my:y1 - my, x0 + mx:x1 - mx]
        mouth_skin = float(self._skin(patch).mean()) if patch.size else 1.0
        p_mulut = ramp(mouth_skin, 0.55, 0.20)

        up = self._upper_region(lm, w, h)
        if up is None:
            upper_skin = 1.0
        else:
            (ux0, uy0, ux1, uy1), inside = up
            upper_skin = float(self._skin(ycrcb[uy0:uy1, ux0:ux1])[inside].mean()) if inside.any() else 1.0
        p_atas = ramp(upper_skin, 0.45, 0.15)

        fx0, fy0, fx1, fy1 = [int(max(0, v)) for v in roi.face_bbox(lm, w, h)]
        face_gray = gray[fy0:fy1, fx0:fx1]
        luma = float(face_gray.mean()) if face_gray.size else 0.0

        return {
            "eye_cv": 1.0 if eye_cv is None else eye_cv, "p_mata": p_mata, "mata": p_mata >= TAU,
            "mouth_skin": mouth_skin, "p_mulut": p_mulut, "mulut": p_mulut >= TAU,
            "upper_skin": upper_skin, "p_atas": p_atas, "atas": p_atas >= TAU,
            "luma": luma, "frame_luma": float(gray.mean()),
        }
