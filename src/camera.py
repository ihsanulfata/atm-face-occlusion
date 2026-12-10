"""Pembaca kamera di thread sendiri: selalu menyimpan frame TERBARU.

Loop pemrosesan tidak lagi menunggu kamera (dan sebaliknya), sehingga lonjakan waktu proses
tidak membuat gambar tertahan. Bila proses lebih lambat dari kamera, frame lama dilewati
(bukan menumpuk), jadi tampilan tetap "hidup" dan tidak tertinggal.
"""
import sys
import threading
import time

import cv2


class CameraStream:
    MAX_READ_FAILS = 30   # gagal baca berturut-turut sebelum kamera dibuka ulang
    MAX_REOPEN = 3        # berapa kali boleh dibuka ulang sebelum menyerah

    def __init__(self, index=0, width=640, height=480, fps=30, mjpg=True, log=print, reopen_wait=1.0,
                 first_frame_tries=15):
        self.index, self.width, self.height, self.fps, self.mjpg = index, width, height, fps, mjpg
        self.log, self.reopen_wait, self.first_frame_tries = log, reopen_wait, first_frame_tries
        self.capture_fps = 0.0       # laju frame yang benar-benar datang dari kamera
        self.dead_reason = None      # terisi bila kamera terputus permanen
        self._cap = None
        self._cond = threading.Condition()
        self._frame, self._seq, self._taken = None, 0, 0
        self._stop = threading.Event()
        self._thread = None

    # ---------- buka kamera ----------
    def _open(self):
        if sys.platform == "win32":
            cap = cv2.VideoCapture(self.index, cv2.CAP_DSHOW)
        else:
            cap = cv2.VideoCapture(self.index)
        if self.mjpg:  # MJPG biasanya membuka 30 fps; urutan set: format, ukuran, lalu fps
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        cap.set(cv2.CAP_PROP_FPS, self.fps)
        return cap

    def _first_frame(self):
        for _ in range(self.first_frame_tries):
            ok, frame = self._cap.read()
            if ok and frame is not None:
                return frame
            time.sleep(0.1)
        return None

    def start(self):
        """Buka kamera dan pastikan benar-benar memberi gambar. RuntimeError bila gagal."""
        self._cap = self._open()
        frame = self._first_frame() if self._cap.isOpened() else None
        if frame is None and self.mjpg:
            self.log("[kamera] mode MJPG tidak memberi gambar, mencoba mode bawaan kamera ...")
            self._cap.release()
            self.mjpg = False
            self._cap = self._open()
            frame = self._first_frame() if self._cap.isOpened() else None
        if frame is None:
            self._cap.release()
            raise RuntimeError("Kamera tidak bisa dibuka atau tidak memberi gambar. Coba --cam 1 atau --cam 2, "
                               "dan tutup aplikasi lain yang memakai kamera (Zoom, Teams, Camera).")
        self._publish(frame)
        try:
            code = int(self._cap.get(cv2.CAP_PROP_FOURCC))
            fourcc = "".join(c for c in (chr((code >> 8 * i) & 0xFF) for i in range(4)) if c.isalnum()) or "?"
            self.log(f"[kamera] {frame.shape[1]}x{frame.shape[0]}, format {fourcc}, "
                     f"diminta {self.fps} fps, dilaporkan driver {self._cap.get(cv2.CAP_PROP_FPS):.0f} fps")
        except (TypeError, ValueError):
            pass
        self._thread = threading.Thread(target=self._run, name="kamera", daemon=True)
        self._thread.start()

    # ---------- thread pembaca ----------
    def _publish(self, frame):
        with self._cond:
            self._frame, self._seq = frame, self._seq + 1
            self._cond.notify_all()

    def _die(self, reason):
        with self._cond:
            self.dead_reason = reason
            self._cond.notify_all()

    def _run(self):
        fails = reopens = n = 0
        t0 = time.perf_counter()
        while not self._stop.is_set():
            ok, frame = self._cap.read()
            if not ok or frame is None:
                fails += 1
                if fails == 1:
                    self.log("[kamera] gagal membaca frame, mencoba lagi ...")
                if fails >= self.MAX_READ_FAILS:
                    reopens += 1
                    if reopens > self.MAX_REOPEN:
                        self._die("kamera terputus (gagal membaca frame berulang kali)")
                        return
                    self.log(f"[kamera] membuka ulang kamera ({reopens}/{self.MAX_REOPEN}) ...")
                    self._cap.release()
                    self._stop.wait(self.reopen_wait)
                    self._cap = self._open()
                    fails = 0
                else:
                    self._stop.wait(0.05)
                continue
            if fails or reopens:
                self.log("[kamera] pulih, pemantauan dilanjutkan.")
            fails = reopens = 0
            self._publish(frame)
            n += 1
            t = time.perf_counter()
            if t - t0 >= 1.0:
                self.capture_fps, n, t0 = n / (t - t0), 0, t

    # ---------- dipakai loop utama ----------
    def read(self, timeout=1.0):
        """Frame terbaru yang belum pernah diambil; None bila timeout atau kamera mati."""
        with self._cond:
            self._cond.wait_for(lambda: self._seq != self._taken or self.dead_reason or self._stop.is_set(), timeout)
            if self._seq != self._taken:
                self._taken = self._seq
                return self._frame
        return None

    def stop(self):
        self._stop.set()
        with self._cond:
            self._cond.notify_all()
        if self._thread is not None:
            self._thread.join(2.0)
        if self._cap is not None and not (self._thread and self._thread.is_alive()):
            self._cap.release()
