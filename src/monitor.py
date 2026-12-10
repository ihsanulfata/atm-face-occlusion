"""Logika pemantauan: menggabungkan detektor, mesin status, pelacak wajah-hilang, dan peringatan.

Dipisah dari skrip kamera agar bisa diuji dengan data sintetis dan waktu simulasi.
"""
from . import alerts, roi
from .status_engine import NORMAL, TIDAK_DINILAI

LBL_MATA, LBL_MULUT, LBL_ATAS = "kacamata hitam", "masker/penutup mulut", "penutup dahi-pipi (kupluk/helm)"
LBL_TANGAN_MATA, LBL_TANGAN_MULUT = "tangan menutupi mata", "tangan menutupi mulut-hidung"
HIDDEN_REASON = "wajah tidak terlihat"
HAND_COVER = 0.30  # bagian ROI yang harus tertutup kotak tangan agar dianggap menutupi


def overlap_frac(box, hand_boxes):
    """Bagian luas `box` yang tertutup kotak-kotak tangan (dijumlahkan, maksimum 1)."""
    bx0, by0, bx1, by1 = box
    area = max((bx1 - bx0) * (by1 - by0), 1)
    tot = 0.0
    for hx0, hy0, hx1, hy1 in hand_boxes:
        iw = max(0, min(bx1, hx1) - max(bx0, hx0))
        ih = max(0, min(by1, hy1) - max(by0, hy0))
        tot += iw * ih / area
    return min(tot, 1.0)


def make_boxes(lm, w, h, feats):
    """Kotak ROI + bendera 'tertutup' (dari pengamatan terakhir) untuk digambar."""
    f = feats or {}
    fb = tuple(int(max(0, v)) for v in roi.face_bbox(lm, w, h))
    return [("mata", roi.eye_box(lm, w, h), f.get("cover_mata", False)),
            ("mulut", roi.nose_mouth_box(lm, w, h), f.get("cover_mulut", False)),
            ("atas", fb, f.get("cover_atas", False))]


class Monitor:
    OBS_DT = 0.1  # detik antar pengamatan (10 kali/detik)

    def __init__(self, heur, engine, hidden, alert_manager, annotate=alerts.render,
                 min_face_px=80, max_yaw=0.30, luma_range=(35, 235), obs_dt=None):
        self.heur, self.engine, self.hidden, self.alerts = heur, engine, hidden, alert_manager
        self.annotate = annotate
        if obs_dt is not None:
            self.OBS_DT = obs_dt  # 0 = amati setiap frame
        self.min_face_px, self.max_yaw, self.luma_range = min_face_px, max_yaw, luma_range
        self._last_obs = -1e9
        self._last_reasons = []
        self._last_lm = None
        self.state = {"status": NORMAL, "reasons": [], "feats": None, "boxes": [], "calibrated": heur.calibrated,
                      "hidden_s": 0.0, "observed": False, "rated": False}

    def calibrate(self, frame):
        """Kalibrasi warna kulit dari wajah terakhir yang terlihat (wajah harus polos)."""
        if self._last_lm is None:
            return False
        h, w = frame.shape[:2]
        ok = self.heur.calibrate(frame, self._last_lm, w, h)
        self.state["calibrated"] = self.heur.calibrated
        return ok

    def reset_calibration(self):
        self.heur.reset_calibration()
        self.state["calibrated"] = False

    def step(self, frame, lm, person_present, now, hands=()):
        """lm = landmark wajah terbesar (atau None); hands = kotak tangan (piksel)."""
        h, w = frame.shape[:2]
        self._last_lm = lm
        st = dict(self.state)
        st["observed"], st["rated"] = False, False
        st["boxes"] = make_boxes(lm, w, h, st.get("feats")) if lm is not None else []

        if now - self._last_obs < self.OBS_DT:
            self.state = st
            return st
        self._last_obs = now
        st["observed"] = True
        n_hidden = self.hidden.update(lm is not None, person_present, now)
        st["hidden_s"] = self.hidden.elapsed(now)

        if lm is not None:
            feats = self.heur.analyze(frame, lm, w, h)
            feats["tangan_mata"] = overlap_frac(roi.eye_box(lm, w, h), hands)
            feats["tangan_mulut"] = overlap_frac(roi.nose_mouth_box(lm, w, h), hands)
            feats["cover_mata"] = feats["mata"] or feats["tangan_mata"] >= HAND_COVER
            feats["cover_mulut"] = feats["mulut"] or feats["tangan_mulut"] >= HAND_COVER
            feats["cover_atas"] = feats["atas"]
            st["feats"] = feats
            st["boxes"] = make_boxes(lm, w, h, feats)

            fx0, _, fx1, _ = roi.face_bbox(lm, w, h)
            msg = None
            if fx1 - fx0 < self.min_face_px:
                msg = "wajah terlalu kecil/jauh"
            elif abs(roi.yaw_proxy(lm, w, h)) > self.max_yaw:
                msg = "wajah belum menghadap kamera"
            elif not (self.luma_range[0] <= feats["frame_luma"] <= self.luma_range[1]):
                msg = "cahaya tidak memadai"

            if msg:
                st["status"], st["reasons"] = TIDAK_DINILAI, [msg]
            else:
                areas = []
                if feats["cover_mata"]:
                    areas.append(LBL_MATA if feats["mata"] else LBL_TANGAN_MATA)
                if feats["cover_mulut"]:
                    areas.append(LBL_MULUT if feats["mulut"] else LBL_TANGAN_MULUT)
                if feats["cover_atas"]:
                    areas.append(LBL_ATAS)
                self.engine.update(len(areas), now)
                self._finish(st, areas)
                st["rated"] = True
        else:
            st["feats"] = None
            self.engine.update(n_hidden, now)
            self._finish(st, [HIDDEN_REASON] if n_hidden else [])
            st["rated"] = True

        self.state = st
        if st["rated"]:
            scores = None
            if st["feats"]:
                scores = {k: round(float(st["feats"][k]), 3)
                          for k in ("p_mata", "p_mulut", "p_atas", "tangan_mata", "tangan_mulut")}
            # dibuat malas: hanya dihitung bila snapshot memang disimpan (hemat 10x salin+gambar per detik)
            shot = (lambda: self.annotate(frame.copy(), st)) if self.annotate else frame
            self.alerts.on_status(self.engine.status, st["reasons"], scores, shot, now)
        return st

    def _finish(self, st, areas):
        if areas:
            self._last_reasons = areas
        st["status"] = self.engine.status
        st["reasons"] = areas or (self._last_reasons if self.engine.status != NORMAL else [])
