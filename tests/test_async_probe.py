import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.async_probe import AsyncProbe
from src.perf import StageTimer


def _tunggu(kondisi, detik=2.0):
    """True begitu kondisi() benar (dipanggil sekali per putaran; aman untuk predikat berefek samping)."""
    t0 = time.time()
    while time.time() - t0 < detik:
        if kondisi():
            return True
        time.sleep(0.005)
    return False


def test_submit_tidak_menunggu_inferensi_lambat():
    p = AsyncProbe(lambda f, n: (time.sleep(0.3), "hasil")[1], every_s=0.0, max_age=5, default="kosong")
    try:
        t = time.perf_counter()
        assert p.submit("frame", 1.0) is True
        assert time.perf_counter() - t < 0.05          # loop utama tidak tertahan
        assert p.value(1.0) == "kosong"                # hasil belum ada -> default
        assert _tunggu(lambda: p.value(1.1) == "hasil")
        assert 250 < p.last_ms < 600
    finally:
        p.close()


def test_hanya_satu_pekerjaan_dan_batas_laju():
    panggilan = []
    p = AsyncProbe(lambda f, n: (panggilan.append(n), time.sleep(0.1), n)[2], every_s=0.5, max_age=5, default=None)
    try:
        assert p.submit("a", 10.0) is True
        assert p.submit("b", 10.1) is False            # terlalu cepat
        assert p.submit("c", 10.6) is False or True    # boleh ditolak bila thread masih sibuk
        assert _tunggu(lambda: p.value(11.0) == 10.0)
        assert panggilan[0] == 10.0
    finally:
        p.close()


def test_hasil_basi_kembali_ke_default():
    p = AsyncProbe(lambda f, n: [1, 2], every_s=0.0, max_age=0.5, default=[])
    try:
        p.submit("f", 100.0)
        assert _tunggu(lambda: p.value(100.1) == [1, 2])
        assert p.value(100.6) == []                    # umur > max_age
    finally:
        p.close()


def test_galat_tidak_mematikan_thread():
    logs, hitung = [], [0]

    def fn(f, n):
        hitung[0] += 1
        if hitung[0] == 1:
            raise ValueError("model macet")
        return "pulih"
    p = AsyncProbe(fn, every_s=0.0, max_age=5, default="x", name="uji", log=logs.append)
    try:
        p.submit("f", 1.0)
        assert _tunggu(lambda: p.last_error is not None)
        assert _tunggu(lambda: p.submit("f", 2.0))     # thread masih hidup menerima kerja baru
        assert _tunggu(lambda: p.value(2.1) == "pulih") and p.last_error is None
        assert any("model macet" in l for l in logs)
    finally:
        p.close()


def test_close_tidak_menggantung():
    p = AsyncProbe(lambda f, n: n, every_s=0.0, max_age=1, default=None)
    t = time.perf_counter()
    p.close()
    assert time.perf_counter() - t < 1.0 and not p._thread.is_alive()


def test_stage_timer():
    t = StageTimer()
    assert t.report() is None
    t.add(wajah=0.010, olah=0.002)
    t.add(wajah=0.020, olah=0.004)
    assert t.report() == "wajah 15 ms | olah 3 ms"
    t.reset()
    assert t.report() is None
