# Monitor ATM: Deteksi Penyamaran Wajah

Prototipe sistem peringatan dini di ATM. Kamera memantau pengguna, lalu sistem menilai apakah wajah tertutup
**kacamata hitam**, **masker/penutup mulut**, **kupluk/helm**, **tangan**, atau **wajah tidak terlihat**, dan memberi
peringatan bertingkat: **Normal (hijau) → Waspada (kuning) → Siaga (merah)**. Pada Siaga, sistem membunyikan alarm,
menyimpan snapshot, dan mencatat kejadian. Keputusan tindak lanjut tetap di tangan petugas; sistem **tidak mengenali identitas**.

Dashboard satu halaman menampilkan status berwarna dan video langsung. Rancangan lengkap ada di `docs/`.

## Persyaratan
- **Webcam** dan **Python 3.10 – 3.13** (uji otomatis pada 3.10, 3.11, 3.12, 3.13).
- **Windows 64-bit, Linux x86_64, atau macOS Apple Silicon (M1 dan seterusnya).** Mac Intel, Linux ARM (Raspberry Pi),
  dan Windows ARM belum didukung karena pustaka mediapipe tidak menyediakan paketnya.
- **Internet** saat pertama kali dijalankan (model diunduh otomatis ke `models/`).

## Instalasi (sekali saja)
```
git clone https://github.com/ihsanulfata/atm-face-occlusion.git
cd atm-face-occlusion
```
- **Windows:** klik dua kali `setup.bat`
- **Linux / macOS:** `bash setup.sh`

Skrip membuat folder `.venv` dan memasang semua paket (beberapa menit). Cara manual (semua sistem):
```
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt        # Windows: .venv\Scripts\python.exe
```

## Menjalankan
- **Windows:** klik dua kali `jalankan.bat`
- **Linux / macOS:** `bash jalankan.sh`
- atau: `.venv\Scripts\python.exe scripts\run_all.py` (Windows) / `.venv/bin/python scripts/run_all.py`

Jendela kamera terbuka, dashboard menyala, dan browser terbuka otomatis di `http://127.0.0.1:8501`.
Berhenti: tekan `q` di jendela kamera atau `Ctrl+C` di terminal; keduanya ikut berhenti. Di macOS, izinkan akses
kamera untuk Terminal bila diminta.

Opsi ditulis setelah perintah dan diteruskan ke worker, mis. `jalankan.bat --cam 1 --no-sound --kepekaan seimbang`:

| Opsi | Fungsi |
|---|---|
| `--cam 1` | pakai kamera lain bila kamera 0 tidak terbuka |
| `--no-sound` | matikan bunyi alarm |
| `--kepekaan cepat\|seimbang\|lama` | kecepatan respons (lihat bagian Kepekaan) |
| `--no-hands`, `--no-person` | matikan deteksi tangan / aturan wajah-hilang |
| `--perf` | cetak waktu per tahap tiap 5 detik (cari penghambat FPS) |
| `--no-browser`, `--dash-port N` | jangan buka browser / ganti port dashboard |

Tombol di jendela kamera: `q` keluar, `c` kalibrasi warna kulit (wajah polos menghadap kamera), `x` hapus kalibrasi,
`d` tampil/sembunyi angka debug.

## Bila ada masalah
| Gejala | Penyebab / solusi |
|---|---|
| `python` tidak dikenali | Pasang Python dari python.org dan centang **Add python.exe to PATH**. |
| `.venv belum ada` | Jalankan `setup.bat` (atau `bash setup.sh`) dulu. |
| Kamera tidak bisa dibuka | Coba `--cam 1`; tutup Zoom/Teams/aplikasi Camera yang memakai kamera. |
| FPS rendah (~20) | Lihat tulisan `FPS x (kamera y)` di video. Bila *kamera* rendah, tambah cahaya ruangan atau coba `--no-mjpg`. |
| Gagal mengunduh model | Pastikan internet aktif saat pertama kali dijalankan; program mencoba 3 kali dan memberi tahu cara unduh manual. |
| Dashboard kosong ("MONITOR TIDAK AKTIF") | Worker belum berjalan; pakai `jalankan.bat` agar keduanya menyala bersamaan. |
| PowerShell menolak `activate` | Tidak perlu `activate`; skrip di atas memanggil Python di dalam `.venv` langsung. |

## Privasi
`snapshots/` (foto wajah saat Siaga), `data/atm.db` (catatan kejadian), dan `data/live.*` berisi data pribadi. Semuanya
sudah dikecualikan di `.gitignore`, **jangan di-commit atau dibagikan**. Dashboard dan siaran video hanya bisa dibuka dari
komputer yang sama (127.0.0.1). Kata sandi dashboard opsional: set variabel lingkungan `ATM_DASH_PASSWORD`.

## Kepekaan (kecepatan respons)
`--kepekaan cepat|seimbang|lama`. Penghalus status berbasis **waktu** (`TimedStatusEngine`), jadi latensinya sama di
berapa pun FPS-nya. Hasil simulasi 30 fps (frame sintetis, `tests/test_timed_engine.py`):

| | lama (makalah) | seimbang | cepat (bawaan) |
|---|---|---|---|
| WASPADA setelah 1 area tertutup | 0,93 dtk | 0,47 dtk | 0,27 dtk |
| SIAGA setelah 2 area tertutup | 0,93 dtk | 0,87 dtk | 0,57 dtk |
| Kembali NORMAL setelah dibuka | 1,33 dtk | 0,73 dtk | 0,40 dtk |
| Wajah hilang (helm): WASPADA / SIAGA | 3,3 / 7,3 dtk | 2,0 / 5,9 dtk | 1,3 / 4,6 dtk |
| Sentuhan sesaat memicu WASPADA mulai | 1,0 dtk | 0,5 dtk | 0,3 dtk |

SIAGA (bunyi + snapshot + catatan) sengaja lebih lambat dari WASPADA dan tidak terpicu oleh dua area yang tertutup
kurang dari 0,6 dtk.

## Cara kerja ringkas
Dua proses terpisah yang hanya berkomunikasi lewat berkas dan HTTP lokal, jadi dashboard yang lambat tidak mengganggu deteksi:

    kamera → [worker: run_monitor.py] → status + snapshot + SQLite (data/atm.db)
                       │                  data/live.json, data/live.jpg
                       └─ video MJPEG di 127.0.0.1:8600 ──→ [dashboard: Streamlit]  → browser

Kamera dibaca di thread sendiri, detektor tangan/orang berjalan di latar belakang, dan siaran video hanya meng-*encode*
frame bila ada penonton. Dashboard dijalankan terpisah dengan `python -m streamlit run dashboard/app.py`.

## Pengujian
```
.venv\Scripts\python.exe -m pytest      # Windows
.venv/bin/python -m pytest              # Linux / macOS
```
Semua tes harus lulus (98 tes). Tes otomatis juga berjalan di GitHub Actions (`.github/workflows/tests.yml`).

## Struktur
- `scripts/` `run_all.py` (satu perintah), `run_monitor.py` (worker), `demo_roi.py` (demo ROI), `diagnose.py`
- `dashboard/app.py` dashboard Streamlit satu halaman (konfigurasi di `.streamlit/config.toml`)
- `src/camera.py` kamera di thread sendiri · `src/async_probe.py` detektor lambat di latar belakang
- `src/stream.py` siaran MJPEG · `src/live.py` status + frame ke dashboard · `src/perf.py`, `src/clock.py`
- `src/roi.py` ROI dari landmark · `src/heuristics.py` detektor berbasis aturan (baseline pembanding CNN)
- `src/status_engine.py`, `src/profiles.py` status Normal/Waspada/Siaga dan profil kepekaan
- `src/monitor.py`, `src/alerts.py`, `src/storage.py`, `src/person.py`, `src/hands.py`, `src/models.py` pemantauan, peringatan, SQLite, deteksi orang/tangan, unduh model
- `tests/` uji unit · `docs/` makalah · `data/`, `models/`, `snapshots/` (isi tidak di-commit)

## Tim
1. Sahrul Maulana Ma’arif — 24103041019
2. Muhammad Ihsanul Fata — 24103041057
3. Muhammad Naufal Hidayat — 24103041015
4. Zakaria Yahya — 24103041106
