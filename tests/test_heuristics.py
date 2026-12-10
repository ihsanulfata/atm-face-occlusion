import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.heuristics import OcclusionHeuristics
from synth import H, W, balaclava, base_frame, landmarks, mask, sunglasses

def run(frame):
    return OcclusionHeuristics(calib_path="tmp_no_calib.json").analyze(frame, landmarks(), W, H)


def test_polos_tidak_ada_area_tertutup():
    r = run(base_frame())
    assert not r["mata"] and not r["mulut"] and not r["atas"], r


def test_kacamata_hitam_hanya_area_mata():
    r = run(sunglasses(base_frame()))
    assert r["mata"] and not r["mulut"] and not r["atas"], r


def test_masker_hanya_area_mulut():
    for color in [(200, 120, 40), (235, 235, 235), (30, 30, 30)]:   # biru, putih, hitam
        r = run(mask(base_frame(), color))
        assert r["mulut"] and not r["mata"] and not r["atas"], (color, r)


def test_masker_dan_kacamata_hitam_dua_area():
    r = run(sunglasses(mask(base_frame())))
    assert r["mata"] and r["mulut"], r


def test_kupluk_ninja_mulut_dan_atas():
    r = run(balaclava(base_frame()))
    assert r["mulut"] and r["atas"] and not r["mata"], r


def test_kalibrasi_menyimpan_dan_polos_tetap_normal(tmp_path):
    h = OcclusionHeuristics(calib_path=str(tmp_path / "calib.json"))
    assert h.calibrate(base_frame(), landmarks(), W, H)
    assert h.calibrated and (tmp_path / "calib.json").exists()
    r = h.analyze(base_frame(), landmarks(), W, H)
    assert not r["mata"] and not r["mulut"] and not r["atas"], r
    assert OcclusionHeuristics(calib_path=str(tmp_path / "calib.json")).calibrated
