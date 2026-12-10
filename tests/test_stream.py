import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.stream import MjpegServer


@pytest.fixture
def server():
    s = MjpegServer(port=0, max_fps=60, log=lambda *_: None)   # port 0 = bebas, dipilih OS
    assert s.start()
    yield s
    s.stop()


def _pump(server, stop):
    i = 0
    while not stop.is_set():
        server.push(np.full((48, 64, 3), (i * 7) % 250, np.uint8))
        i += 1
        time.sleep(0.01)


def _baca_frame_mjpeg(url, jumlah):
    """Urai aliran multipart sederhana: kembalikan `jumlah` gambar JPEG yang sudah didekode."""
    out, buf = [], b""
    with urllib.request.urlopen(url, timeout=5) as r:
        assert "multipart/x-mixed-replace" in r.headers["Content-Type"]
        while len(out) < jumlah:
            buf += r.read(4096)
            while True:
                a, b = buf.find(b"\xff\xd8"), buf.find(b"\xff\xd9")
                if a < 0 or b < a:
                    break
                out.append(cv2.imdecode(np.frombuffer(buf[a:b + 2], np.uint8), cv2.IMREAD_COLOR))
                buf = buf[b + 2:]
    return out


def test_aliran_mjpeg_berisi_frame_valid(server):
    stop = threading.Event()
    threading.Thread(target=_pump, args=(server, stop), daemon=True).start()
    try:
        frames = _baca_frame_mjpeg(f"http://127.0.0.1:{server.port}/stream.mjpg", 5)
    finally:
        stop.set()
    assert len(frames) == 5 and all(f is not None and f.shape == (48, 64, 3) for f in frames)
    assert len({int(f[0, 0, 0]) for f in frames}) > 1          # frame benar-benar berganti


def test_snapshot_dan_404(server):
    server.push(np.full((48, 64, 3), 100, np.uint8))
    with urllib.request.urlopen(f"http://127.0.0.1:{server.port}/snapshot.jpg", timeout=5) as r:
        assert r.headers["Content-Type"] == "image/jpeg"
        assert cv2.imdecode(np.frombuffer(r.read(), np.uint8), cv2.IMREAD_COLOR).shape == (48, 64, 3)
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(f"http://127.0.0.1:{server.port}/lain", timeout=5)
    assert e.value.code == 404


def test_tanpa_penonton_tidak_ada_encode(server, monkeypatch):
    n = []
    real = cv2.imencode
    monkeypatch.setattr(cv2, "imencode", lambda *a, **k: (n.append(1), real(*a, **k))[1])
    for _ in range(50):
        server.push(np.zeros((48, 64, 3), np.uint8))
    assert n == []                                              # push hanya menyimpan referensi


def test_port_terpakai_tidak_menjatuhkan_worker(server):
    logs = []
    kedua = MjpegServer(port=server.port, log=logs.append)
    assert kedua.start() is False and any("tidak aktif" in l for l in logs)


def test_hanya_loopback(server):
    assert server.host == "127.0.0.1" and server._httpd.server_address[0] == "127.0.0.1"


def test_stop_menutup_port():
    s = MjpegServer(port=0, log=lambda *_: None)
    s.start()
    port = s.port
    s.stop()
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), timeout=0.3).close()
