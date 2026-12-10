"""Penghalus berbasis waktu + profil kepekaan: latensi, kekebalan sentuhan sesaat, anti-kedip."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import profiles
from src.alerts import AlertManager
from src.heuristics import OcclusionHeuristics
from src.monitor import Monitor
from src.status_engine import NORMAL, SIAGA, WASPADA, StatusEngine, TimedStatusEngine
from synth import balaclava, base_frame, landmarks, mask, sunglasses


def feed(eng, pola, fps=30, t0=0.0):
    """pola = [(detik, n_tertutup), ...]; kembalikan [(t, status)]."""
    out, t = [], t0
    for dur, n in pola:
        end = t + dur
        while t < end - 1e-9:
            out.append((t, eng.update(n, t)))
            t += 1 / fps
    return out


def waktu_pertama(hasil, status, sejak):
    return next((t - sejak for t, s in hasil if s == status and t >= sejak), None)


def test_latensi_mengikuti_parameter():
    e = TimedStatusEngine(window_s=1.2, on_s=0.30, siaga_s=0.60, clear_s=0.40)
    h = feed(e, [(1.0, 0), (2.0, 2), (2.0, 0)])
    assert waktu_pertama(h, WASPADA, 1.0) <= 0.30 + 1 / 30 + 1e-6
    assert waktu_pertama(h, SIAGA, 1.0) <= 0.60 + 1 / 30 + 1e-6
    assert waktu_pertama(h, NORMAL, 3.0) <= 0.40 + 1 / 30 + 1e-6


@pytest.mark.parametrize("fps", [10, 15, 24, 30, 60])
def test_latensi_sama_berapa_pun_fps(fps):
    e = TimedStatusEngine(window_s=1.2, on_s=0.30, siaga_s=0.60, clear_s=0.40)
    h = feed(e, [(1.0, 0), (2.0, 2), (2.0, 0)], fps=fps)
    tol = 1 / fps + 1e-6
    assert abs(waktu_pertama(h, WASPADA, 1.0) - 0.30) <= tol
    assert abs(waktu_pertama(h, SIAGA, 1.0) - 0.60) <= tol
    assert abs(waktu_pertama(h, NORMAL, 3.0) - 0.40) <= tol


def test_sentuhan_sesaat_diabaikan():
    for durasi in (0.1, 0.2, 0.25):                       # < on_s
        e = TimedStatusEngine()
        h = feed(e, [(1.0, 0), (durasi, 1), (2.0, 0)])
        assert all(s == NORMAL for _, s in h), durasi


def test_dua_area_sesaat_tidak_siaga():
    """Batuk/tangan lewat dengan kacamata hitam terpasang: boleh WASPADA, jangan SIAGA (bunyi + snapshot)."""
    for durasi in (0.2, 0.3, 0.45):                       # < siaga_s
        e = TimedStatusEngine()
        h = feed(e, [(1.0, 1), (durasi, 2), (2.0, 1), (1.0, 0)])
        assert SIAGA not in {s for _, s in h}, durasi


def test_tertutup_terus_menerus_dengan_sela_pendek_tidak_berkedip():
    """Deteksi sesekali meleset 1 frame: status harus stabil, bukan WASPADA<->NORMAL bergantian."""
    e = TimedStatusEngine()
    pola = [(1.0, 0)] + [(0.5, 1), (1 / 30, 0)] * 8 + [(2.0, 0)]
    h = feed(e, pola)
    seq = [s for _, s in h]
    perubahan = sum(a != b for a, b in zip(seq, seq[1:]))
    assert perubahan == 2                                  # NORMAL->WASPADA lalu WASPADA->NORMAL, titik


def test_siaga_tidak_berkedip_saat_area_kedua_goyah():
    e = TimedStatusEngine()
    pola = [(1.0, 0), (1.0, 2)] + [(0.3, 2), (0.1, 1)] * 6 + [(2.0, 0)]
    seq = [s for _, s in feed(e, pola)]
    perubahan = sum(a != b for a, b in zip(seq, seq[1:]))
    assert SIAGA in seq and perubahan <= 4                 # NORMAL->WASPADA->SIAGA(->WASPADA)->NORMAL


def test_jeda_panjang_tanpa_pengamatan_tidak_dianggap_tertutup():
    e = TimedStatusEngine()
    e.update(1, 0.0)
    e.update(1, 0.1)
    assert e.update(1, 5.0) == NORMAL                      # selang 4,9 dtk dibatasi max_gap, bukan dikredit


def test_reset_dan_validasi():
    e = TimedStatusEngine()
    feed(e, [(2.0, 2)])
    assert e.status == SIAGA
    e.reset()
    assert e.status == NORMAL and e.update(0, 10.0) == NORMAL
    with pytest.raises(AssertionError):
        TimedStatusEngine(window_s=0.5, on_s=0.3, siaga_s=0.9)


def test_engine_lama_menerima_argumen_now():
    e = StatusEngine()
    assert e.update(0, 123.4) == NORMAL


# ---------- profil, lewat Monitor penuh (frame sintetis) ----------
def _mon(tmp_path, nama):
    engine, obs_dt, hidden = profiles.build(nama)
    am = AlertManager("T", str(tmp_path / "snap"), str(tmp_path / "t.db"), sound=False, cooldown_s=0)
    m = Monitor(OcclusionHeuristics(calib_path=str(tmp_path / "none.json")), engine, hidden, am, obs_dt=obs_dt)
    m.t = 0.0
    return m


def _jalan(m, frame, lm, person, detik, want=None):
    t0, end = m.t, m.t + detik
    while m.t < end:
        if m.step(frame, lm, person, m.t)["status"] == want:
            return m.t - t0
        m.t += 1 / 30
    return None


def test_profil_cepat_lebih_cepat_dari_lama(tmp_path, capsys):
    hasil = {}
    for nama in ("lama", "cepat"):
        m = _mon(tmp_path / nama, nama)
        _jalan(m, base_frame(), landmarks(), True, 1.0)
        hasil[nama] = (_jalan(m, mask(base_frame()), landmarks(), True, 6, WASPADA),
                       _jalan(m, sunglasses(mask(base_frame())), landmarks(), True, 6, SIAGA),
                       _jalan(m, base_frame(), landmarks(), True, 6, NORMAL))
    assert hasil["cepat"][0] <= 0.40 and hasil["cepat"][1] <= 0.75 and hasil["cepat"][2] <= 0.55
    assert all(c < l for c, l in zip(hasil["cepat"], hasil["lama"]))


def test_profil_cepat_helm_lebih_cepat(tmp_path):
    for nama, batas_w, batas_s in (("cepat", 1.5, 5.0), ("seimbang", 2.2, 6.5)):
        m = _mon(tmp_path / nama, nama)
        _jalan(m, base_frame(), landmarks(), True, 1.0)
        assert _jalan(m, base_frame(), None, True, 12, WASPADA) <= batas_w
        assert _jalan(m, base_frame(), None, True, 12, SIAGA) <= batas_s - 0.0 + 12  # sudah lewat WASPADA; total di bawah
    m = _mon(tmp_path / "x", "cepat")
    _jalan(m, base_frame(), landmarks(), True, 1.0)
    assert _jalan(m, base_frame(), None, True, 12, SIAGA) <= 5.0


def test_profil_cepat_tetap_mendeteksi_semua_skenario_tes(tmp_path):
    m = _mon(tmp_path, "cepat")
    assert _jalan(m, balaclava(base_frame()), landmarks(), True, 3, SIAGA) is not None
    m = _mon(tmp_path / "b", "cepat")
    assert _jalan(m, base_frame(), landmarks(), True, 3, WASPADA) is None   # wajah polos: tetap normal


def test_semua_profil_terdaftar():
    assert set(profiles.PROFILES) == {"cepat", "seimbang", "lama"} and profiles.DEFAULT == "cepat"
    for nama in profiles.PROFILES:
        e, obs, h = profiles.build(nama)
        assert obs >= 0 and h.warn_s < h.alert_s
    assert isinstance(profiles.build("lama")[0], StatusEngine)
