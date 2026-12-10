"""Siaran video MJPEG dari worker, supaya dashboard menampilkan video yang mulus.

Browser memutar aliran multipart/x-mixed-replace secara native (tanpa menyegarkan halaman Streamlit).
Hanya melayani 127.0.0.1 (video wajah tidak boleh terbuka ke jaringan). Frame baru di-encode HANYA
bila ada penonton, jadi tanpa dashboard biayanya nol. Worker tidak bergantung pada dashboard.
"""
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2

BOUNDARY = "frame"


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # jangan kotori terminal worker
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        owner = self.server.owner
        if path == "/stream.mjpg":
            self._stream(owner)
        elif path == "/snapshot.jpg":
            _, jpg = owner.next_jpeg(-1, timeout=2.0)
            if jpg is None:
                self.send_error(503, "belum ada frame")
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(jpg)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(jpg)
        else:
            self.send_error(404)

    def _stream(self, owner):
        self.send_response(200)
        self.send_header("Content-Type", f"multipart/x-mixed-replace; boundary={BOUNDARY}")
        self.send_header("Cache-Control", "no-store, private")
        self.send_header("Pragma", "no-cache")
        self.end_headers()
        last = -1
        try:
            while not owner.stopped:
                seq, jpg = owner.next_jpeg(last, timeout=1.0)
                if jpg is None:
                    continue
                last = seq
                self.wfile.write(f"--{BOUNDARY}\r\nContent-Type: image/jpeg\r\nContent-Length: {len(jpg)}\r\n\r\n".encode())
                self.wfile.write(jpg)
                self.wfile.write(b"\r\n")
        except OSError:  # penonton menutup halaman
            pass


class MjpegServer:
    def __init__(self, host="127.0.0.1", port=8600, max_fps=30, quality=75, log=print):
        self.host, self.port, self.min_dt, self.quality, self.log = host, port, 1.0 / max_fps, quality, log
        self._httpd, self._thread = None, None
        self._cond = threading.Condition()
        self._frame, self._seq = None, 0
        self._jpg, self._jpg_seq, self._jpg_t = None, -1, 0.0
        self._stop = threading.Event()

    @property
    def stopped(self):
        return self._stop.is_set()

    def start(self):
        """True bila server berjalan. Bila port terpakai, kembalikan False (worker jalan terus)."""
        try:
            self._httpd = ThreadingHTTPServer((self.host, self.port), _Handler)
        except OSError as e:
            self.log(f"[peringatan] Siaran video tidak aktif (port {self.port} tidak bisa dipakai: {e}). "
                     "Dashboard akan memakai gambar per detik.")
            return False
        self._httpd.owner, self._httpd.daemon_threads = self, True
        self.port = self._httpd.server_address[1]
        self._thread = threading.Thread(target=self._httpd.serve_forever, kwargs={"poll_interval": 0.2},
                                        name="siaran-video", daemon=True)
        self._thread.start()
        return True

    def push(self, frame_bgr):
        """Simpan frame terbaru (hanya referensi, tanpa encode: murah). Frame tidak boleh diubah lagi."""
        with self._cond:
            self._frame, self._seq = frame_bgr, self._seq + 1
            self._cond.notify_all()

    def next_jpeg(self, last_seq, timeout=1.0):
        """(seq, jpeg) untuk frame yang lebih baru dari last_seq; (last_seq, None) bila timeout."""
        with self._cond:
            if not self._cond.wait_for(lambda: self._seq > last_seq or self._stop.is_set(), timeout) or self._frame is None:
                return last_seq, None
            frame, seq = self._frame, self._seq
        gap = self.min_dt - (time.monotonic() - self._jpg_t)
        if gap > 0:  # batasi laju maksimum
            time.sleep(gap)
            with self._cond:
                frame, seq = self._frame, self._seq
        with self._cond:
            if self._jpg_seq == seq:  # sudah di-encode untuk penonton lain
                return seq, self._jpg
        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, self.quality])
        if not ok:
            return last_seq, None
        with self._cond:
            self._jpg, self._jpg_seq, self._jpg_t = buf.tobytes(), seq, time.monotonic()
            return seq, self._jpg

    def stop(self):
        self._stop.set()
        with self._cond:
            self._cond.notify_all()
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
