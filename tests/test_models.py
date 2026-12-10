import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import models


def _urlretrieve(skenario):
    """skenario: daftar aksi per percobaan: 'ok' | 'putus' (tulis sebagian lalu error) | 'kecil'."""
    aksi = iter(skenario)
    panggilan = []

    def fake(url, dst):
        panggilan.append(url)
        a = next(aksi)
        if a == "ok":
            Path(dst).write_bytes(b"x" * 200_000)
        elif a == "kecil":
            Path(dst).write_bytes(b"<html>403</html>")
        else:
            Path(dst).write_bytes(b"x" * 5_000)
            raise ConnectionResetError("koneksi terputus")
    return fake, panggilan


def test_unduh_sukses_tanpa_sisa_berkas_sementara(tmp_path, monkeypatch):
    fake, n = _urlretrieve(["ok"])
    monkeypatch.setattr(models.urllib.request, "urlretrieve", fake)
    tujuan = tmp_path / "m" / "model.task"
    assert models.ensure_model("http://x", tujuan, wait_s=0) == str(tujuan)
    assert tujuan.stat().st_size == 200_000 and not list(tujuan.parent.glob("*.part")) and len(n) == 1


def test_putus_di_tengah_tidak_meninggalkan_model_separuh(tmp_path, monkeypatch):
    fake, n = _urlretrieve(["putus", "putus", "putus"])
    monkeypatch.setattr(models.urllib.request, "urlretrieve", fake)
    tujuan = tmp_path / "model.task"
    with pytest.raises(RuntimeError, match="Gagal mengunduh model.task"):
        models.ensure_model("http://x", tujuan, wait_s=0)
    assert not tujuan.exists() and not list(tmp_path.glob("*.part")) and len(n) == 3


def test_berhasil_pada_percobaan_kedua(tmp_path, monkeypatch):
    fake, n = _urlretrieve(["putus", "ok"])
    monkeypatch.setattr(models.urllib.request, "urlretrieve", fake)
    tujuan = tmp_path / "model.task"
    models.ensure_model("http://x", tujuan, wait_s=0)
    assert tujuan.stat().st_size == 200_000 and len(n) == 2


def test_halaman_galat_kecil_ditolak(tmp_path, monkeypatch):
    fake, _ = _urlretrieve(["kecil", "kecil", "kecil"])
    monkeypatch.setattr(models.urllib.request, "urlretrieve", fake)
    with pytest.raises(RuntimeError, match="terlalu kecil"):
        models.ensure_model("http://x", tmp_path / "model.task", wait_s=0)
    assert not (tmp_path / "model.task").exists()


def test_model_rusak_dari_unduhan_lama_diunduh_ulang(tmp_path, monkeypatch):
    tujuan = tmp_path / "model.task"
    tujuan.write_bytes(b"x" * 5_000)                       # sisa unduhan yang gagal (perilaku lama)
    fake, n = _urlretrieve(["ok"])
    monkeypatch.setattr(models.urllib.request, "urlretrieve", fake)
    models.ensure_model("http://x", tujuan, wait_s=0)
    assert tujuan.stat().st_size == 200_000 and len(n) == 1


def test_model_valid_tidak_diunduh_lagi(tmp_path, monkeypatch):
    tujuan = tmp_path / "model.task"
    tujuan.write_bytes(b"x" * 300_000)
    monkeypatch.setattr(models.urllib.request, "urlretrieve", lambda *a: pytest.fail("tidak boleh mengunduh"))
    assert models.ensure_model("http://x", tujuan) == str(tujuan)
