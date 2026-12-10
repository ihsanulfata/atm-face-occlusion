"""Monitor ATM - satu halaman: kamera langsung + tombol info (pojok kanan atas).

Jalankan dari folder root proyek (worker deteksi berjalan di terminal lain):
    python -m streamlit run dashboard/app.py

Halaman ini HANYA membaca data/live.jpg dan data/live.json yang ditulis scripts/run_monitor.py.
Kata sandi opsional: set variabel lingkungan ATM_DASH_PASSWORD.
"""
import hmac
import html
import json
import os
import socket
import time
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("ATM_DATA_DIR", ROOT / "data"))
LIVE_IMG, LIVE_META = DATA / "live.jpg", DATA / "live.json"
STALE_S = 5.0  # tanpa data baru selama ini -> dianggap monitor mati
STREAM_PORT = int(os.environ.get("ATM_STREAM_PORT", "8600"))  # siaran MJPEG dari worker

TIM = [
    ("Sahrul Maulana Ma’arif", "24103041019"),
    ("Muhammad Ihsanul Fata", "24103041057"),
    ("Muhammad Naufal Hidayat", "24103041015"),
    ("Zakaria Yahya", "24103041106"),
]
TENTANG = """
**Monitor ATM** adalah sistem peringatan dini penyamaran wajah di ATM. Kamera memantau pengguna
secara langsung, lalu sistem menilai apakah area wajah tertutup oleh **kacamata hitam**,
**masker/penutup mulut**, atau **penutup dahi-pipi** (kupluk/helm), serta apakah wajah tidak terlihat.

**Arti warna status**
- **Normal (hijau):** tidak ada penutup wajah terdeteksi.
- **Waspada (kuning):** satu area tertutup. Belum tentu mencurigakan, cukup diperhatikan.
- **Siaga (merah):** dua area atau lebih tertutup. Snapshot disimpan dan peringatan dibunyikan.

Sistem hanya memberi peringatan, keputusan tindak lanjut tetap di tangan petugas.
Sistem **tidak mengenali identitas** seseorang.
"""

WARNA = {"NORMAL": "#2e9e4f", "WASPADA": "#f5b400", "SIAGA": "#d92c2c", "TIDAK_DINILAI": "#6b7280", "OFFLINE": "#374151"}
TEKS = {"NORMAL": "NORMAL", "WASPADA": "WASPADA", "SIAGA": "SIAGA", "TIDAK_DINILAI": "TIDAK DINILAI",
        "OFFLINE": "MONITOR TIDAK AKTIF"}
PENJELASAN = {
    "NORMAL": "Tidak ada penutup wajah terdeteksi.",
    "WASPADA": "Satu area wajah tertutup. Perlu diperhatikan.",
    "SIAGA": "Dua area atau lebih tertutup. Segera tinjau.",
    "TIDAK_DINILAI": "Wajah belum bisa dinilai (terlalu jauh, menoleh, atau cahaya kurang).",
    "OFFLINE": "Tidak ada data baru dari kamera. Pastikan scripts/run_monitor.py sedang berjalan.",
}
CSS = """
<style>
.st-key-info_box {position: fixed; top: .55rem; right: 4.5rem; z-index: 1000002; width: auto;}
.st-key-info_box button {border-radius: 50%; width: 2.3rem; height: 2.3rem; min-height: 0; padding: 0; font-size: 1.25rem;}
.block-container {padding-top: 3.5rem;}
</style>
"""


def read_live():
    """(meta, jpeg_bytes, umur_detik); meta None bila belum ada siaran."""
    try:
        meta = json.loads(LIVE_META.read_text(encoding="utf-8"))
        age = time.time() - float(meta.get("time", 0))
    except (OSError, ValueError):
        return None, None, None
    try:
        img = LIVE_IMG.read_bytes()
    except OSError:
        img = None
    return meta, img, age


def status_bar(status, reasons, extra=""):
    fg = "#111" if status == "WASPADA" else "#fff"
    detail = PENJELASAN[status]
    if reasons:
        detail += f" Area: {html.escape(', '.join(reasons))}."
    st.markdown(
        f'<div style="background:{WARNA[status]};color:{fg};padding:12px 18px;border-radius:12px;margin-bottom:10px">'
        f'<div style="font-size:1.5rem;font-weight:800;line-height:1.2">{TEKS[status]}</div>'
        f'<div style="font-size:.93rem;margin-top:2px">{detail}{extra}</div></div>', unsafe_allow_html=True)


@st.dialog("Tentang aplikasi")
def dialog_info():
    st.markdown(TENTANG)
    st.markdown("**Anggota tim**")
    st.markdown("\n".join(f"{i}. {nama} — {nim}" for i, (nama, nim) in enumerate(TIM, 1)))


def stream_up():
    """True bila worker sedang menyiarkan video MJPEG (port terbuka)."""
    try:
        socket.create_connection(("127.0.0.1", STREAM_PORT), timeout=0.15).close()
        return True
    except OSError:
        return False


@st.fragment(run_every=0.25)
def panel():
    """Bar status (selalu) + gambar cadangan per detik bila siaran video tidak aktif."""
    meta, img, age = read_live()
    mati = meta is None or age is None or age > STALE_S
    status = "OFFLINE" if mati else meta.get("status", "TIDAK_DINILAI")
    status = status if status in WARNA else "TIDAK_DINILAI"
    hidden = 0 if mati else float(meta.get("hidden_s", 0) or 0)
    status_bar(status, [] if mati else meta.get("reasons", []),
               f" Wajah tidak terlihat {hidden:.0f} detik." if hidden > 0 else "")

    up = stream_up()
    if up != st.session_state.setdefault("stream_up", up):  # siaran menyala/mati -> ganti elemen video
        st.session_state["stream_up"] = up
        st.session_state["stream_t"] = int(time.time())     # src baru agar browser menyambung ulang
        st.rerun()
    if up:
        return
    if img:
        st.image(img, caption="Frame terakhir" if mati else (meta or {}).get("atm"))
    else:
        st.info("Belum ada gambar dari kamera.")


def video():
    """Video MJPEG native dari worker: mulus, tanpa menyegarkan halaman. Src dijaga stabil antar rerun."""
    if st.session_state.get("stream_up"):
        t = st.session_state.setdefault("stream_t", int(time.time()))
        st.markdown(f'<img src="http://127.0.0.1:{STREAM_PORT}/stream.mjpg?t={t}" '
                    'style="width:100%;border-radius:10px" alt="Kamera ATM">', unsafe_allow_html=True)


def gate():
    sandi = os.environ.get("ATM_DASH_PASSWORD")
    if not sandi or st.session_state.get("masuk"):
        return
    st.title("Masuk")
    isi = st.text_input("Kata sandi", type="password")
    if isi and hmac.compare_digest(isi.encode(), sandi.encode()):
        st.session_state["masuk"] = True
        st.rerun()
    elif isi:
        st.error("Kata sandi salah.")
    st.stop()


def main():
    st.set_page_config(page_title="Monitor ATM", layout="centered", initial_sidebar_state="collapsed")
    gate()
    st.markdown(CSS, unsafe_allow_html=True)
    with st.container(key="info_box"):
        if st.button("ⓘ", key="info", help="Tentang aplikasi"):
            dialog_info()
    st.markdown("### Monitor ATM")
    panel()
    video()


main()
