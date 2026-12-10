import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import storage


def test_insert_dan_baca(tmp_path):
    con = storage.connect(str(tmp_path / "t.db"))
    i = storage.insert_event(con, "ATM-001", "SIAGA", ["kacamata hitam", "masker/penutup mulut"],
                             {"p_mata": 0.9}, "snapshots/a.jpg")
    rows = storage.recent_events(con)
    assert rows[0][0] == i and rows[0][3] == "SIAGA" and "masker" in rows[0][4] and rows[0][6] == "MENUNGGU"


def test_status_tidak_valid_ditolak(tmp_path):
    import sqlite3
    import pytest
    con = storage.connect(str(tmp_path / "t.db"))
    with pytest.raises(sqlite3.IntegrityError):
        storage.insert_event(con, "ATM-001", "NORMAL", [], None)
