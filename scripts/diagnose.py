"""Alat diagnosis 'tertutup sendiri'. Jalankan dengan Python milik .venv, dari folder root proyek:

    .venv\\Scripts\\python.exe scripts\\diagnose.py            # uji 5 kombinasi, masing-masing 60 dtk
    .venv\\Scripts\\python.exe scripts\\diagnose.py --seconds 90

Duduklah di depan kamera dan JANGAN menekan apa pun. Tiap kombinasi dimatikan otomatis setelah
batas waktu; bila tertutup lebih dulu, kode keluarnya dicatat dan (di Windows) nama modul yang
crash diambil dari Event Viewer. Ringkasan ditulis ke logs/diagnosis.txt.
"""
import argparse
import re
import subprocess
import sys
import threading
import time
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIGS = [
    ("A  demo_roi (hanya wajah)",            ["scripts/demo_roi.py"]),
    ("B  monitor tanpa orang & tangan",      ["scripts/run_monitor.py", "--no-person", "--no-hands", "--no-sound"]),
    ("C  monitor + tangan",                  ["scripts/run_monitor.py", "--no-person", "--no-sound"]),
    ("D  monitor + orang",                   ["scripts/run_monitor.py", "--no-hands", "--no-sound"]),
    ("E  monitor penuh",                     ["scripts/run_monitor.py", "--no-sound"]),
]
NATIVE = {  # kode keluar Windows (tanpa tanda) -> arti
    0xC0000005: "ACCESS VIOLATION: library native (C++) crash",
    0xC0000409: "FAIL-FAST / abort() di library native",
    0xC000001D: "ILLEGAL INSTRUCTION: CPU tidak mendukung instruksi yang dipakai library",
    0xC0000135: "DLL tidak ditemukan",
    0xC0000142: "DLL gagal diinisialisasi",
    0xC00000FD: "STACK OVERFLOW",
    0xC0000374: "HEAP CORRUPTION (memori rusak)",
}


def explain(code):
    u = code & 0xFFFFFFFF
    return NATIVE.get(u, f"kode 0x{u:08X}" if u > 255 else f"kode {code}")


def env_report():
    lines = [f"Python {sys.version.split()[0]} | {sys.platform} | {sys.executable}"]
    cv = []
    for pkg in ("opencv-python", "opencv-contrib-python", "opencv-python-headless", "mediapipe", "numpy"):
        try:
            v = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            continue
        lines.append(f"  {pkg} {v}")
        if pkg.startswith("opencv"):
            cv.append(pkg)
    if len(cv) > 1:
        lines.append(f"  !! PERINGATAN: {len(cv)} paket OpenCV terpasang bersamaan ({', '.join(cv)}); ini rawan crash acak.")
    return lines


def faulting_module():
    """Windows: baca entri 'Application Error' terbaru dari Event Viewer."""
    if sys.platform != "win32":
        return None
    time.sleep(3)
    try:
        out = subprocess.run(
            ["wevtutil", "qe", "Application", "/c:3", "/rd:true", "/f:text",
             "/q:*[System[Provider[@Name='Application Error']]]"],
            capture_output=True, text=True, timeout=20).stdout
    except Exception:  # noqa: BLE001
        return None
    app = re.search(r"Faulting application name:\s*([^,\r\n]+)", out)
    mod = re.search(r"Faulting module name:\s*([^,\r\n]+)", out)
    when = re.search(r"Date:\s*(.+)", out)
    if not mod:
        return None
    return f"modul crash = {mod.group(1).strip()} (aplikasi {app.group(1).strip() if app else '?'}; {when.group(1).strip() if when else ''})"


def run_one(label, args, seconds, log):
    cmd = [sys.executable, "-X", "faulthandler", *args]
    log(f"\n=== {label} ===\n$ {' '.join(args)}")
    t0 = time.time()
    p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         errors="replace", env={**__import__("os").environ, "PYTHONUNBUFFERED": "1"})
    tail = []

    def pump():
        for line in p.stdout:
            line = line.rstrip()
            if not re.match(r"^(W0000|I0000|INFO:)", line):
                tail.append(line)
                del tail[:-12]
                log("   | " + line)
    th = threading.Thread(target=pump, daemon=True)
    th.start()
    try:
        code = p.wait(timeout=seconds)
        died = True
    except subprocess.TimeoutExpired:
        p.terminate()
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()
        code, died = 0, False
    th.join(2)
    dur = time.time() - t0
    if not died:
        res = f"AMAN (tetap hidup {seconds} dtk, dimatikan oleh alat ini)"
    elif code == 0:
        res = f"BERHENTI NORMAL setelah {dur:.0f} dtk (kode 0)"
        if tail:
            res += f" -> {tail[-1].strip()}"
    else:
        res = f"TERTUTUP setelah {dur:.0f} dtk: {explain(code)}"
        fm = faulting_module()
        if fm:
            res += f"\n        {fm}"
    log(f"  HASIL: {res}")
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=int, default=60)
    args = ap.parse_args()
    logs = ROOT / "logs"
    logs.mkdir(exist_ok=True)
    fh = open(logs / "diagnosis.txt", "w", encoding="utf-8")

    def log(msg):
        print(msg, flush=True)
        fh.write(msg + "\n")
        fh.flush()

    for l in env_report():
        log(l)
    log(f"\nMenguji {len(CONFIGS)} kombinasi, masing-masing maks {args.seconds} dtk. Tetap di depan kamera, jangan tekan apa pun.")
    results = [(label, run_one(label, a, args.seconds, log)) for label, a in CONFIGS]
    log("\n######## RINGKASAN ########")
    for label, res in results:
        log(f"{label:38s} {res}")
    log(f"\nHasil lengkap tersimpan di {logs / 'diagnosis.txt'} -- kirim isi file ini.")


if __name__ == "__main__":
    main()
