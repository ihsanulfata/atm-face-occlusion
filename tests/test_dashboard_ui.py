import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

from src.stream import MjpegServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
APP = str(ROOT / "dashboard" / "app.py")


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("ATM_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("ATM_DASH_PASSWORD", raising=False)
    monkeypatch.setenv("ATM_STREAM_PORT", "1")   # port tertutup: siaran video dianggap mati
    return tmp_path


def _siaran(folder, status, reasons, umur=0.0, hidden=0):
    (folder / "live.json").write_text(json.dumps(
        {"atm": "ATM-001", "status": status, "reasons": reasons, "hidden_s": hidden, "time": time.time() - umur}))
    cv2.imwrite(str(folder / "live.jpg"), np.zeros((48, 64, 3), np.uint8))


def _teks(at):
    return " ".join(m.value for m in at.markdown)


def _jalan():
    return AppTest.from_file(APP, default_timeout=30).run()


def test_tanpa_siaran_tampil_monitor_tidak_aktif(data_dir):
    at = _jalan()
    assert not at.exception and "MONITOR TIDAK AKTIF" in _teks(at)


def test_status_live_tampil(data_dir):
    _siaran(data_dir, "SIAGA", ["kacamata hitam", "masker"], hidden=4)
    teks = _teks(_jalan())
    assert "SIAGA" in teks and "kacamata hitam" in teks and "tidak terlihat 4 detik" in teks


def test_siaran_basi_dianggap_mati(data_dir):
    _siaran(data_dir, "SIAGA", [], umur=60)
    assert "MONITOR TIDAK AKTIF" in _teks(_jalan())


def test_tombol_info_membuka_daftar_tim(data_dir):
    at = _jalan()
    assert [b.key for b in at.button] == ["info"]
    at.button(key="info").click().run()
    assert not at.exception
    teks = _teks(at)
    for nama, nim in [("Sahrul Maulana Ma’arif", "24103041019"), ("Muhammad Ihsanul Fata", "24103041057"),
                      ("Muhammad Naufal Hidayat", "24103041015"), ("Zakaria Yahya", "24103041106")]:
        assert nama in teks and nim in teks
    assert "Monitor ATM" in teks


def test_kata_sandi(data_dir, monkeypatch):
    monkeypatch.setenv("ATM_DASH_PASSWORD", "rahasia")
    at = _jalan()
    assert at.text_input[0].label == "Kata sandi" and not at.button
    at.text_input[0].input("salah").run()
    assert at.error and not at.button
    at.text_input[0].input("rahasia").run()
    assert not at.error and [b.key for b in at.button] == ["info"]


def test_video_mjpeg_dipakai_bila_siaran_aktif(data_dir, monkeypatch):
    srv = MjpegServer(port=0, log=lambda *_: None)
    assert srv.start()
    try:
        monkeypatch.setenv("ATM_STREAM_PORT", str(srv.port))
        _siaran(data_dir, "NORMAL", [])
        at = _jalan()
        assert not at.exception
        teks = _teks(at)
        assert f"http://127.0.0.1:{srv.port}/stream.mjpg" in teks and "<img" in teks
        assert not at.get("image")                      # tidak ada gambar cadangan ganda
    finally:
        srv.stop()


def test_gambar_cadangan_bila_siaran_mati(data_dir):
    _siaran(data_dir, "NORMAL", [])
    at = _jalan()
    assert not at.exception and "stream.mjpg" not in _teks(at)
    assert len(at.get("image")) == 1                    # live.jpg tampil sebagai cadangan
