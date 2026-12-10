import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.camera import CameraStream


class FakeCap:
    """Kamera palsu. skenario dikendalikan lewat atribut kelas."""
    opened = True
    gagal_dari = None      # nomor pembacaan (1-based) mulai gagal
    gagal_sampai = None    # nomor pembacaan terakhir yang gagal (None = selamanya)
    tidur = 0.002
    instances = []
    n = 0
    lock = threading.Lock()

    def __init__(self, *a, **k):
        FakeCap.instances.append(self)
        self.props = {}
        self.released = False

    def set(self, prop, val):
        self.props[prop] = val
        return True

    def get(self, prop):
        return {cv2.CAP_PROP_FPS: 30.0, cv2.CAP_PROP_FOURCC: cv2.VideoWriter_fourcc(*"MJPG")}.get(prop, 0.0)

    def isOpened(self):
        return FakeCap.opened

    def release(self):
        self.released = True

    def read(self):
        time.sleep(FakeCap.tidur)
        with FakeCap.lock:
            FakeCap.n += 1
            n = FakeCap.n
        a, b = FakeCap.gagal_dari, FakeCap.gagal_sampai
        if a is not None and n >= a and (b is None or n <= b):
            return False, None
        return True, np.full((48, 64, 3), n % 250, np.uint8)


@pytest.fixture(autouse=True)
def kamera_palsu(monkeypatch):
    FakeCap.opened, FakeCap.gagal_dari, FakeCap.gagal_sampai, FakeCap.tidur = True, None, None, 0.002
    FakeCap.instances, FakeCap.n = [], 0
    monkeypatch.setattr(cv2, "VideoCapture", FakeCap)
    monkeypatch.setattr(CameraStream, "MAX_READ_FAILS", 3)


def _cam(**kw):
    logs = []
    return CameraStream(log=logs.append, reopen_wait=0.01, **kw), logs


def test_baca_frame_terbaru_dan_meminta_mjpg_30fps():
    cam, logs = _cam()
    cam.start()
    try:
        assert cam.read(1.0) is not None
        props = FakeCap.instances[0].props
        assert props[cv2.CAP_PROP_FPS] == 30 and props[cv2.CAP_PROP_FOURCC] == cv2.VideoWriter_fourcc(*"MJPG")
        assert any("MJPG" in l for l in logs)
    finally:
        cam.stop()


def test_pembaca_lambat_dapat_frame_terbaru_bukan_antrean():
    cam, _ = _cam()
    cam.start()
    try:
        a = cam.read(1.0)
        time.sleep(0.3)                  # pemroses "macet": kamera terus menghasilkan frame
        b = cam.read(1.0)
        assert int(b[0, 0, 0]) != int(a[0, 0, 0]) and FakeCap.n > 20   # lompat ke yang terbaru
    finally:
        cam.stop()


def test_read_tidak_mengembalikan_frame_yang_sama_dua_kali():
    FakeCap.tidur = 0.05
    cam, _ = _cam()
    cam.start()
    try:
        cam.read(1.0)
        assert cam.read(0.005) is None   # frame berikutnya belum datang
    finally:
        cam.stop()


def test_pulih_dari_gagal_baca_sesaat():
    FakeCap.gagal_dari, FakeCap.gagal_sampai = 20, 24
    cam, logs = _cam()
    cam.start()
    try:
        t0 = time.time()
        while FakeCap.n < 60 and time.time() - t0 < 3:
            cam.read(0.2)
        assert FakeCap.n >= 60 and cam.dead_reason is None
        assert any("gagal membaca" in l for l in logs) and any("pulih" in l for l in logs)
    finally:
        cam.stop()


def test_kamera_mati_total_memberi_alasan():
    FakeCap.gagal_dari = 20
    cam, logs = _cam()
    cam.start()
    try:
        t0 = time.time()
        while cam.dead_reason is None and time.time() - t0 < 5:
            cam.read(0.2)
        assert cam.dead_reason and "terputus" in cam.dead_reason
        assert sum("membuka ulang" in l for l in logs) == CameraStream.MAX_REOPEN
    finally:
        cam.stop()


def test_gagal_buka_memberi_galat_jelas():
    FakeCap.opened = False
    cam, _ = _cam()
    with pytest.raises(RuntimeError, match="Kamera tidak bisa dibuka"):
        cam.start()


def test_mjpg_bermasalah_jatuh_ke_mode_bawaan(monkeypatch):
    """Sebagian webcam membeku di MJPG: harus otomatis mencoba lagi tanpa MJPG."""
    class MjpgRusak(FakeCap):
        def read(self):
            if cv2.CAP_PROP_FOURCC in self.props:
                time.sleep(0.001)
                return False, None
            return super().read()
    monkeypatch.setattr(cv2, "VideoCapture", MjpgRusak)
    cam, logs = _cam(first_frame_tries=3)
    cam.start()
    try:
        assert cam.read(1.0) is not None and cam.mjpg is False
        assert any("mode bawaan" in l for l in logs)
    finally:
        cam.stop()
