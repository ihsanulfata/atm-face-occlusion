"""Satu perintah untuk menjalankan SEMUANYA: worker deteksi + dashboard (browser dibuka otomatis).

    python scripts/run_all.py [opsi worker, mis. --cam 1 --no-sound --perf] [--no-browser] [--dash-port 8501]

Berhenti: tekan q di jendela kamera, atau Ctrl+C di terminal. Keduanya akan dihentikan bersamaan.
Dashboard hanya dibuka untuk komputer ini (127.0.0.1); pakai --dash-host 0.0.0.0 bila memang perlu dari jaringan.
"""
import argparse
import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def port_busy(port, host="127.0.0.1"):
    try:
        socket.create_connection((host, port), timeout=0.2).close()
        return True            # ada yang mendengarkan
    except OSError:
        pass
    with socket.socket() as s:
        try:
            s.bind((host, port))
            return False
        except OSError:
            return True


def free_port(start=8501, tries=30):
    for p in range(start, start + tries):
        if not port_busy(p):
            return p
    raise RuntimeError(f"Tidak ada port kosong di {start}-{start + tries - 1}")


def wait_http(url, timeout, alive=lambda: True):
    """True bila url menjawab 200 sebelum timeout; berhenti lebih awal bila alive() False."""
    end = time.time() + timeout
    while time.time() < end and alive():
        try:
            with urllib.request.urlopen(url, timeout=1) as r:
                if r.status == 200:
                    return True
        except OSError:
            time.sleep(0.3)
    return False


def stream_port_from(worker_args, env=os.environ):
    """Port siaran video: dari --stream-port milik worker, kalau tidak dari ATM_STREAM_PORT, kalau tidak 8600."""
    for i, a in enumerate(worker_args):
        if a == "--stream-port" and i + 1 < len(worker_args):
            return int(worker_args[i + 1])
        if a.startswith("--stream-port="):
            return int(a.split("=", 1)[1])
    return int(env.get("ATM_STREAM_PORT", "8600"))


def stop(proc, name):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            print(f"[peringatan] {name} tidak berhenti, dipaksa.")
            proc.kill()
            proc.wait()


def main(argv=None):
    ap = argparse.ArgumentParser(description="Jalankan worker deteksi + dashboard sekaligus. "
                                 "Opsi lain (mis. --cam 1, --no-sound, --perf) diteruskan ke worker.")
    ap.add_argument("--dash-port", type=int, default=8501)
    ap.add_argument("--dash-host", default="127.0.0.1")
    ap.add_argument("--no-browser", action="store_true", help="jangan buka browser otomatis")
    ap.add_argument("--worker", default=str(ROOT / "scripts" / "run_monitor.py"), help=argparse.SUPPRESS)
    args, worker_args = ap.parse_known_args(argv)

    py = sys.executable   # pakai Python yang sama (.venv) untuk keduanya
    env = {**os.environ, "ATM_STREAM_PORT": str(stream_port_from(worker_args))}
    port = free_port(args.dash_port)
    if port != args.dash_port:
        print(f"[info] port {args.dash_port} terpakai, dashboard memakai port {port}.")

    print("[mulai] worker deteksi ...")
    worker = subprocess.Popen([py, args.worker, *worker_args], cwd=ROOT, env=env)
    dash = None
    code = 0
    try:
        print("[mulai] dashboard ...")
        dash = subprocess.Popen(
            [py, "-m", "streamlit", "run", str(ROOT / "dashboard" / "app.py"),
             "--server.port", str(port), "--server.address", args.dash_host, "--server.headless", "true",
             "--browser.gatherUsageStats", "false"], cwd=ROOT, env=env)
        url = f"http://127.0.0.1:{port}"
        both_alive = lambda: worker.poll() is None and dash.poll() is None  # noqa: E731
        if wait_http(f"{url}/_stcore/health", 90, both_alive):
            print(f"\n[dashboard] siap: {url}   (tekan q di jendela kamera atau Ctrl+C untuk berhenti)\n")
            if not args.no_browser:
                webbrowser.open(url)
        while both_alive():
            time.sleep(0.3)
        if worker.poll() is not None:
            code = worker.returncode
            print(f"[selesai] worker berhenti (kode {code}); dashboard ikut dihentikan.")
        else:
            code = 1
            print(f"[galat] dashboard berhenti sendiri (kode {dash.returncode}); worker ikut dihentikan.")
    except KeyboardInterrupt:
        print("\n[berhenti] Ctrl+C diterima, menghentikan semuanya ...")
    finally:
        if dash is not None:
            stop(dash, "dashboard")
        stop(worker, "worker")
    return code


if __name__ == "__main__":
    sys.exit(main())
