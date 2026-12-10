import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import run_all

pytest.importorskip("streamlit")


def _port_kosong():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _tutup(port):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.3).close()
        return False
    except OSError:
        return True


def _worker(tmp_path, isi):
    f = tmp_path / "worker_palsu.py"
    f.write_text(isi, encoding="utf-8")
    return str(f)


def _jalan(tmp_path, worker_isi, port, timeout=90, tunggu_teks=None, sinyal=None):
    out = tmp_path / "out.txt"
    with open(out, "w", encoding="utf-8") as fh:
        p = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "run_all.py"), "--worker", _worker(tmp_path, worker_isi),
                              "--no-browser", "--dash-port", str(port)], cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT)
        if tunggu_teks:
            t0 = time.time()
            while tunggu_teks not in out.read_text(encoding="utf-8") and time.time() - t0 < 60 and p.poll() is None:
                time.sleep(0.2)
            assert p.poll() is None, out.read_text(encoding="utf-8")
            p.send_signal(sinyal)
        try:
            p.wait(timeout)
        except subprocess.TimeoutExpired:
            p.kill()
            raise
    return p.returncode, out.read_text(encoding="utf-8")


def test_port_terpakai_dilewati():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen()
    port = s.getsockname()[1]
    try:
        assert run_all.port_busy(port) is True
        assert run_all.free_port(port) > port
    finally:
        s.close()


def test_port_siaran_dari_argumen_atau_env():
    assert run_all.stream_port_from(["--cam", "1", "--stream-port", "9001"], {}) == 9001
    assert run_all.stream_port_from(["--stream-port=9002"], {}) == 9002
    assert run_all.stream_port_from([], {"ATM_STREAM_PORT": "9003"}) == 9003
    assert run_all.stream_port_from([], {}) == 8600


def test_wait_http_berhenti_bila_proses_mati():
    t = time.time()
    assert run_all.wait_http("http://127.0.0.1:1/x", 30, alive=lambda: False) is False
    assert time.time() - t < 2


def test_worker_selesai_menghentikan_dashboard(tmp_path):
    port = _port_kosong()
    kode, teks = _jalan(tmp_path, "import time; print('worker jalan'); time.sleep(8)\n", port)
    assert kode == 0, teks
    assert f"[dashboard] siap: http://127.0.0.1:{port}" in teks and "worker berhenti (kode 0)" in teks
    assert _tutup(port)                                   # dashboard ikut mati


def test_worker_gagal_langsung_menghentikan_semua(tmp_path):
    port = _port_kosong()
    t = time.time()
    kode, teks = _jalan(tmp_path, "import sys; print('kamera tidak ada'); sys.exit(3)\n", port)
    assert kode == 3 and "kode 3" in teks
    assert time.time() - t < 30                           # tidak menunggu dashboard siap 90 dtk
    assert _tutup(port)


@pytest.mark.skipif(sys.platform == "win32", reason="SIGINT ke proses tunggal hanya andal di POSIX")
def test_ctrl_c_menghentikan_keduanya(tmp_path):
    port = _port_kosong()
    pid_file = tmp_path / "pid.txt"
    isi = f"import os, time\nopen(r'{pid_file}', 'w').write(str(os.getpid()))\ntime.sleep(120)\n"
    kode, teks = _jalan(tmp_path, isi, port, timeout=20, tunggu_teks="[dashboard] siap", sinyal=signal.SIGINT)
    assert "Ctrl+C diterima" in teks and _tutup(port)
    pid = int(pid_file.read_text())
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)                                   # worker palsu sudah mati
