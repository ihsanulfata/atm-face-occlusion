#!/usr/bin/env bash
# Siapkan lingkungan (Linux x86_64 / macOS Apple Silicon): membuat .venv dan memasang paket. Cukup sekali.
set -e
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
command -v "$PY" >/dev/null 2>&1 || { echo "python3 tidak ditemukan. Pasang Python 3.10 - 3.13 dulu."; exit 1; }
"$PY" -c 'import sys; sys.exit(0 if (3, 10) <= sys.version_info[:2] <= (3, 13) else 1)' \
  || echo "[peringatan] Versi Python ini belum diuji. Disarankan Python 3.10 sampai 3.13."
[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
echo
echo "Selesai. Jalankan aplikasi dengan:  bash jalankan.sh"
echo "Catatan: saat pertama kali dijalankan, model diunduh otomatis, jadi perlu internet."
