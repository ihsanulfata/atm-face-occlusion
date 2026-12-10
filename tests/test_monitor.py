"""Simulasi skenario ATM dengan waktu virtual (tanpa kamera)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pytest

from src import alerts, roi, storage
from src.alerts import AlertManager
from src.heuristics import OcclusionHeuristics
from src.monitor import Monitor
from src.status_engine import NORMAL, SIAGA, TIDAK_DINILAI, WASPADA, HiddenFaceTracker, StatusEngine
from synth import H, W, balaclava, base_frame, landmarks, mask, sunglasses


@pytest.fixture
def mon(tmp_path):
    am = AlertManager("ATM-TEST", str(tmp_path / "snap"), str(tmp_path / "t.db"), sound=False, cooldown_s=10)
    m = Monitor(OcclusionHeuristics(calib_path=str(tmp_path / "none.json")), StatusEngine(), HiddenFaceTracker(), am)
    m.t = 0.0
    return m


def run(m, frame, lm, person, seconds, dt=1 / 30, hands=()):
    end = m.t + seconds
    while m.t < end:
        m.step(frame, lm, person, m.t, hands)
        m.t += dt
    return m.state


def events(m):
    return storage.recent_events(m.alerts.con, 50)[::-1]


def test_wajah_polos_normal_tanpa_kejadian(mon):
    s = run(mon, base_frame(), landmarks(), True, 3)
    assert s["status"] == NORMAL and events(mon) == []


def test_masker_saja_waspada_tanpa_snapshot(mon):
    s = run(mon, mask(base_frame()), landmarks(), True, 3)
    assert s["status"] == WASPADA and "masker/penutup mulut" in s["reasons"]
    ev = events(mon)
    assert [e[3] for e in ev] == ["WASPADA"] and ev[0][5] is None
    assert not list(Path(mon.alerts.snap_dir).glob("*.jpg"))


def test_kacamata_hitam_saja_waspada(mon):
    s = run(mon, sunglasses(base_frame()), landmarks(), True, 3)
    assert s["status"] == WASPADA and s["reasons"] == ["kacamata hitam"]


def test_masker_dan_kacamata_hitam_siaga_dengan_snapshot(mon):
    s = run(mon, sunglasses(mask(base_frame())), landmarks(), True, 3)
    assert s["status"] == SIAGA
    ev = events(mon)
    assert [e[3] for e in ev] == ["SIAGA"]
    assert Path(ev[0][5]).exists()


def test_kupluk_ninja_siaga(mon):
    s = run(mon, balaclava(base_frame()), landmarks(), True, 3)
    assert s["status"] == SIAGA
    assert "penutup dahi-pipi (kupluk/helm)" in s["reasons"]


def test_helm_penuh_wajah_hilang_waspada_lalu_siaga(mon):
    f = base_frame()
    s = run(mon, f, None, True, 1.5)
    assert s["status"] == NORMAL            # belum melewati jeda 2 detik
    s = run(mon, f, None, True, 2.5)        # total 4 dtk
    assert s["status"] == WASPADA and s["reasons"] == ["wajah tidak terlihat"]
    s = run(mon, f, None, True, 4.0)        # total 8 dtk
    assert s["status"] == SIAGA
    assert [e[3] for e in events(mon)] == ["WASPADA", "SIAGA"]


def test_tidak_ada_orang_tidak_ada_alarm(mon):
    s = run(mon, base_frame(), None, False, 10)
    assert s["status"] == NORMAL and events(mon) == []


def test_wajah_menoleh_tidak_dinilai_tanpa_alarm(mon):
    lm = landmarks()
    lm[1].x += 0.12                          # hidung bergeser jauh = menoleh
    s = run(mon, sunglasses(mask(base_frame())), lm, True, 3)
    assert s["status"] == TIDAK_DINILAI and events(mon) == []


def test_kembali_normal_setelah_penutup_dilepas(mon):
    run(mon, sunglasses(mask(base_frame())), landmarks(), True, 3)
    assert mon.engine.status == SIAGA
    s = run(mon, base_frame(), landmarks(), True, 3)
    assert s["status"] == NORMAL


def test_snapshot_tidak_spam_saat_cooldown(mon):
    f_cover, f_ok = sunglasses(mask(base_frame())), base_frame()
    run(mon, f_cover, landmarks(), True, 2)
    run(mon, f_ok, landmarks(), True, 2)
    run(mon, f_cover, landmarks(), True, 2)  # siaga lagi < 10 dtk: kejadian dicatat, snapshot tidak
    ev = events(mon)
    assert [e[3] for e in ev] == ["SIAGA", "SIAGA"]
    assert ev[0][5] is not None and ev[1][5] is None


# ---------- tangan menutupi wajah ----------
def test_tangan_menutupi_mulut_waspada_dan_meminta_lepas(mon):
    lm = landmarks()
    s = run(mon, base_frame(), lm, True, 3, hands=[roi.nose_mouth_box(lm, W, H)])
    assert s["status"] == WASPADA and s["reasons"] == ["tangan menutupi mulut-hidung"]
    assert alerts.instruction(s["status"], s["reasons"])[1] == "tangan dari mulut/hidung"
    assert [e[3] for e in events(mon)] == ["WASPADA"]


def test_tangan_di_mata_dan_mulut_siaga(mon):
    lm = landmarks()
    s = run(mon, base_frame(), lm, True, 3, hands=[roi.eye_box(lm, W, H), roi.nose_mouth_box(lm, W, H)])
    assert s["status"] == SIAGA


def test_tangan_jauh_dari_wajah_diabaikan(mon):
    s = run(mon, base_frame(), landmarks(), True, 3, hands=[(0, 0, 60, 60)])
    assert s["status"] == NORMAL and events(mon) == []


def test_tangan_lewat_sebentar_diabaikan(mon):
    lm = landmarks()
    run(mon, base_frame(), lm, True, 2)
    run(mon, base_frame(), lm, True, 0.4, hands=[roi.nose_mouth_box(lm, W, H)])   # 0,4 dtk saja
    s = run(mon, base_frame(), lm, True, 2)
    assert s["status"] == NORMAL and events(mon) == []


# ---------- pesan untuk pengguna ----------
def test_instruksi_lepas_untuk_masker_dan_kacamata():
    lines = alerts.instruction(SIAGA, ["kacamata hitam", "masker/penutup mulut"])
    assert lines[0] == "MOHON LEPAS PENUTUP WAJAH ANDA"
    assert "kacamata hitam" in lines[1] and "masker" in lines[1]


def test_instruksi_wajah_tidak_terlihat():
    lines = alerts.instruction(WASPADA, ["wajah tidak terlihat"])
    assert lines[0] == "WAJAH ANDA TIDAK TERLIHAT" and "hadap kamera" in lines[1]


def test_tanpa_instruksi_saat_normal_atau_tidak_dinilai():
    assert alerts.instruction(NORMAL, []) == []
    assert alerts.instruction(TIDAK_DINILAI, ["wajah belum menghadap kamera"]) == []


def test_render_menggambar_kotak_permintaan(mon):
    f = sunglasses(mask(base_frame()))
    s = run(mon, f, landmarks(), True, 3)
    before = f.copy()
    alerts.render(f, s)
    bottom = f[-80:-20, 20:-20]
    assert (bottom != before[-80:-20, 20:-20]).any()      # kotak permintaan tergambar di bawah
    assert tuple(f[-30, 40]) != tuple(before[-30, 40])


def test_snapshot_beranotasi_hanya_dibuat_bila_disimpan(tmp_path):
    """Frame beranotasi mahal (salin+gambar): hanya boleh dibuat saat snapshot SIAGA benar-benar ditulis."""
    n = []
    am = AlertManager("ATM-TEST", str(tmp_path / "snap"), str(tmp_path / "t.db"), sound=False, cooldown_s=10)
    m = Monitor(OcclusionHeuristics(calib_path=str(tmp_path / "none.json")), StatusEngine(), HiddenFaceTracker(), am,
                annotate=lambda fr, st: (n.append(1), fr)[1])
    m.t = 0.0
    run(m, base_frame(), landmarks(), True, 3)                       # normal: tidak ada snapshot
    run(m, mask(base_frame()), landmarks(), True, 3)                 # waspada: tidak ada snapshot
    assert n == []
    run(m, sunglasses(mask(base_frame())), landmarks(), True, 3)     # siaga: tepat satu snapshot
    assert len(n) == 1 and len(list(Path(am.snap_dir).glob("*.jpg"))) == 1
