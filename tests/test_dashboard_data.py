import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import storage
from src.live import LivePublisher


def _isi(con):
    a = storage.insert_event(con, "ATM-001", "WASPADA", ["masker"], {"p_mulut": 0.8}, None)
    b = storage.insert_event(con, "ATM-001", "SIAGA", ["kacamata hitam", "masker"], {"p_mata": 0.9}, "snapshots/x.jpg")
    c = storage.insert_event(con, "ATM-002", "SIAGA", ["masker", "kacamata hitam"], {}, "snapshots/y.jpg")
    return a, b, c


def test_filter_kueri(tmp_path):
    con = storage.connect(str(tmp_path / "t.db"))
    a, b, c = _isi(con)
    assert [r[0] for r in storage.query_events(con)] == [c, b, a]
    assert {r[0] for r in storage.query_events(con, statuses=["SIAGA"])} == {b, c}
    assert [r[0] for r in storage.query_events(con, atm="ATM-002")] == [c]
    assert storage.query_events(con, since="2999-01-01T00:00:00") == []
    assert storage.atm_codes(con) == ["ATM-001", "ATM-002"]


def test_tinjauan_dan_ringkasan(tmp_path):
    con = storage.connect(str(tmp_path / "t.db"))
    a, b, c = _isi(con)
    assert storage.review_event(con, b, "VALID", " orang memakai topeng ")
    assert storage.review_event(con, c, "ALARM_PALSU")
    ev = storage.get_event(con, b)
    assert ev[7] == "VALID" and ev[8] == "orang memakai topeng" and ev[9] is not None
    assert storage.review_summary(con) == {"MENUNGGU": 1, "VALID": 1, "ALARM_PALSU": 1}
    storage.review_event(con, b, "MENUNGGU")  # tinjauan dibatalkan
    assert storage.get_event(con, b)[9] is None
    assert storage.review_event(con, 9999, "VALID") is False
    with pytest.raises(ValueError):
        storage.review_event(con, b, "ASAL")


def test_migrasi_database_lama(tmp_path):
    import sqlite3
    path = str(tmp_path / "lama.db")
    old = sqlite3.connect(path)
    old.executescript("""CREATE TABLE deteksi_event (id INTEGER PRIMARY KEY AUTOINCREMENT, atm_kode TEXT NOT NULL,
        waktu TEXT NOT NULL, status TEXT NOT NULL CHECK (status IN ('WASPADA','SIAGA')), area_tertutup TEXT,
        skor TEXT, snapshot_path TEXT, hasil_tinjauan TEXT NOT NULL DEFAULT 'MENUNGGU', catatan TEXT);""")
    old.commit()
    old.close()
    con = storage.connect(path)
    assert "ditinjau_pada" in {r[1] for r in con.execute("PRAGMA table_info(deteksi_event)")}


def test_live_publisher_status_cepat_gambar_jarang(tmp_path):
    pub = LivePublisher(str(tmp_path), every_s=0.5, status_every_s=0.1)
    frame = np.zeros((48, 64, 3), np.uint8)
    state = {"status": "NORMAL", "reasons": [], "hidden_s": 3.14}
    assert pub.publish(frame, state, "ATM-001", now=10.0) is True
    assert (pub.img_writes, pub.meta_writes) == (1, 1)
    assert pub.publish(frame, state, "ATM-001", now=10.05) is False        # terlalu cepat untuk keduanya
    assert pub.publish(frame, state, "ATM-001", now=10.11) is True         # status saja
    assert (pub.img_writes, pub.meta_writes) == (1, 2)
    state2 = {"status": "SIAGA", "reasons": ["masker"], "hidden_s": 3.14}
    assert pub.publish(frame, state2, "ATM-001", now=10.12) is True        # perubahan status: SEGERA, tanpa menunggu
    assert (pub.img_writes, pub.meta_writes) == (1, 3)
    assert pub.publish(frame, state2, "ATM-001", now=10.6) is True         # gambar ikut ditulis
    assert pub.img_writes == 2
    meta = json.loads((tmp_path / "live.json").read_text(encoding="utf-8"))
    assert meta["status"] == "SIAGA" and meta["reasons"] == ["masker"] and meta["hidden_s"] == 3.1
    assert (tmp_path / "live.jpg").stat().st_size > 100
    assert not list(tmp_path.glob("*.tmp"))
