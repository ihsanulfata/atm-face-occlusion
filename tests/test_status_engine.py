import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.status_engine import NORMAL, SIAGA, WASPADA, HiddenFaceTracker, StatusEngine


def feed(e, n, times):
    for _ in range(times):
        e.update(n)
    return e.status


def test_normal_waspada_siaga():
    e = StatusEngine(m=15, k=10)
    assert feed(e, 0, 15) == NORMAL
    assert feed(e, 1, 10) == WASPADA
    assert feed(e, 2, 10) == SIAGA


def test_kesalahan_sesaat_diabaikan():
    e = StatusEngine(m=15, k=10)
    feed(e, 0, 15)
    assert feed(e, 2, 3) == NORMAL          # 3 pengamatan saja tidak cukup
    assert feed(e, 0, 15) == NORMAL


def test_histeresis_tidak_berkedip():
    e = StatusEngine(m=15, k=10)
    feed(e, 2, 15)
    assert e.status == SIAGA
    assert feed(e, 0, 3) == SIAGA           # baru 3 pengamatan normal: tetap siaga
    assert feed(e, 0, 12) == NORMAL         # lalu benar-benar turun


def test_turun_dari_siaga_ke_waspada():
    e = StatusEngine(m=15, k=10)
    feed(e, 2, 15)
    assert feed(e, 1, 15) == WASPADA


def test_wajah_hilang_waspada_lalu_siaga():
    t = HiddenFaceTracker(warn_s=2.0, alert_s=6.0)
    assert t.update(False, True, 0.0) == 0
    assert t.update(False, True, 1.9) == 0
    assert t.update(False, True, 2.1) == 1
    assert t.update(False, True, 6.1) == 2
    assert t.update(True, True, 6.2) == 0   # wajah muncul: reset
    assert t.update(False, True, 6.3) == 0


def test_tidak_ada_orang_tidak_memicu():
    t = HiddenFaceTracker()
    for s in range(0, 30):
        assert t.update(False, False, float(s)) == 0
