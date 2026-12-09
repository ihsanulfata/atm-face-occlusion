#!/usr/bin/env bash
# Jalankan worker deteksi + dashboard sekaligus. Opsi diteruskan, mis.:  bash jalankan.sh --cam 1 --no-sound
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || { echo ".venv belum ada. Jalankan dulu:  bash setup.sh"; exit 1; }
exec .venv/bin/python scripts/run_all.py "$@"
