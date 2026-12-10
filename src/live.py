"""Siaran status ke dashboard: frame terbaru + status disimpan ke berkas (penulisan atomik).

Dashboard hanya MEMBACA berkas ini, sehingga kelambatan/kegagalan dashboard tidak mengganggu deteksi.
"""
import json
import os
import time
from pathlib import Path

import cv2


class LivePublisher:
    """Status ditulis sering (cepat terlihat di dashboard), gambar cadangan lebih jarang (lebih berat)."""

    def __init__(self, folder="data", every_s=0.2, quality=70, status_every_s=0.1):
        self.dir = Path(folder)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.img_path, self.meta_path = self.dir / "live.jpg", self.dir / "live.json"
        self.every_s, self.status_every_s, self.quality = every_s, status_every_s, quality
        self._t_img = self._t_meta = -1e9
        self._last_key = None
        self.img_writes = self.meta_writes = 0   # untuk diagnosis/tes

    @staticmethod
    def _atomic(path, data):
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, path)  # pembaca tidak pernah melihat berkas setengah jadi

    def publish(self, view_bgr, state, atm, now):
        """Tulis status (tiap status_every_s, dan SEGERA saat status/alasan berubah) dan gambar (tiap every_s).
        `now` = jam yang sama dengan loop (detik). True bila ada yang ditulis."""
        key = (state["status"], tuple(state["reasons"]))
        do_meta = key != self._last_key or now - self._t_meta >= self.status_every_s
        do_img = now - self._t_img >= self.every_s
        if not (do_meta or do_img):
            return False
        wrote = False
        try:  # Windows menolak menimpa berkas yang sedang dibaca: lewati saja, coba lagi nanti
            if do_img:
                ok, buf = cv2.imencode(".jpg", view_bgr, [cv2.IMWRITE_JPEG_QUALITY, self.quality])
                if ok:
                    self._atomic(self.img_path, buf.tobytes())
                    self._t_img, wrote = now, True
                    self.img_writes += 1
            if do_meta:
                meta = {"atm": atm, "status": state["status"], "reasons": list(state["reasons"]),
                        "hidden_s": round(float(state.get("hidden_s", 0.0)), 1), "time": time.time()}
                self._atomic(self.meta_path, json.dumps(meta).encode("utf-8"))
                self._t_meta, self._last_key, wrote = now, key, True
                self.meta_writes += 1
        except OSError:
            return False
        return wrote
