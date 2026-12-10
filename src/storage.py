"""Penyimpanan kejadian ke SQLite (skema disederhanakan dari rancangan makalah)."""
import json
import sqlite3
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS deteksi_event (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  atm_kode TEXT NOT NULL,
  waktu TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('WASPADA','SIAGA')),
  area_tertutup TEXT NOT NULL,
  skor TEXT,
  snapshot_path TEXT,
  hasil_tinjauan TEXT NOT NULL DEFAULT 'MENUNGGU'
    CHECK (hasil_tinjauan IN ('MENUNGGU','VALID','ALARM_PALSU')),
  catatan TEXT
);
CREATE INDEX IF NOT EXISTS idx_event_waktu ON deteksi_event(waktu DESC);
"""


def connect(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    kolom = {r[1] for r in con.execute("PRAGMA table_info(deteksi_event)")}
    if "ditinjau_pada" not in kolom:  # migrasi untuk database lama
        con.execute("ALTER TABLE deteksi_event ADD COLUMN ditinjau_pada TEXT")
        con.commit()
    return con


def insert_event(con, atm_kode, status, areas, skor, snapshot_path=None, waktu=None):
    waktu = waktu or datetime.now().isoformat(timespec="seconds")
    cur = con.execute(
        "INSERT INTO deteksi_event (atm_kode, waktu, status, area_tertutup, skor, snapshot_path) "
        "VALUES (?,?,?,?,?,?)",
        (atm_kode, waktu, status, ", ".join(areas), json.dumps(skor, default=float), snapshot_path),
    )
    con.commit()
    return cur.lastrowid


def recent_events(con, limit=20):
    return con.execute(
        "SELECT id, waktu, atm_kode, status, area_tertutup, snapshot_path, hasil_tinjauan "
        "FROM deteksi_event ORDER BY id DESC LIMIT ?", (limit,)).fetchall()


# ---------- dipakai dashboard ----------
HASIL = ("MENUNGGU", "VALID", "ALARM_PALSU")
_KOLOM = "id, waktu, atm_kode, status, area_tertutup, skor, snapshot_path, hasil_tinjauan, catatan, ditinjau_pada"


def query_events(con, statuses=None, atm=None, since=None, until=None, limit=500):
    """Kejadian terbaru dulu. since/until berupa teks ISO ('2026-11-18T00:00:00')."""
    sql, args = f"SELECT {_KOLOM} FROM deteksi_event WHERE 1=1", []
    if statuses:
        sql += f" AND status IN ({','.join('?' * len(statuses))})"
        args += list(statuses)
    if atm:
        sql += " AND atm_kode = ?"
        args.append(atm)
    if since:
        sql += " AND waktu >= ?"
        args.append(since)
    if until:
        sql += " AND waktu <= ?"
        args.append(until)
    return con.execute(sql + " ORDER BY id DESC LIMIT ?", args + [limit]).fetchall()


def get_event(con, event_id):
    return con.execute(f"SELECT {_KOLOM} FROM deteksi_event WHERE id = ?", (event_id,)).fetchone()


def review_event(con, event_id, hasil, catatan="", waktu=None):
    """Simpan hasil tinjauan petugas. True bila kejadian ditemukan."""
    if hasil not in HASIL:
        raise ValueError(f"hasil harus salah satu dari {HASIL}")
    waktu = waktu or datetime.now().isoformat(timespec="seconds")
    cur = con.execute("UPDATE deteksi_event SET hasil_tinjauan=?, catatan=?, ditinjau_pada=? WHERE id=?",
                      (hasil, catatan.strip() or None, None if hasil == "MENUNGGU" else waktu, event_id))
    con.commit()
    return cur.rowcount == 1


def atm_codes(con):
    return [r[0] for r in con.execute("SELECT DISTINCT atm_kode FROM deteksi_event ORDER BY atm_kode")]


def daily_counts(con, since=None):
    """[(tanggal, status, jumlah)] per hari."""
    sql, args = "SELECT substr(waktu, 1, 10), status, COUNT(*) FROM deteksi_event", []
    if since:
        sql += " WHERE waktu >= ?"
        args.append(since)
    return con.execute(sql + " GROUP BY 1, 2 ORDER BY 1", args).fetchall()


def review_summary(con):
    """{'MENUNGGU': n, 'VALID': n, 'ALARM_PALSU': n}"""
    out = dict.fromkeys(HASIL, 0)
    out.update(dict(con.execute("SELECT hasil_tinjauan, COUNT(*) FROM deteksi_event GROUP BY 1").fetchall()))
    return out
