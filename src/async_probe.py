"""Jalankan detektor yang lambat (tangan, orang) di thread sendiri.

Loop utama hanya menyerahkan frame dan mengambil hasil terakhir; ia TIDAK PERNAH menunggu inferensi,
sehingga detektor berat tidak lagi menyebabkan frame tersendat.
"""
import threading
import time


class AsyncProbe:
    def __init__(self, fn, every_s, max_age, default, name="probe", log=print):
        """fn(frame, now) -> hasil. Hasil lebih tua dari max_age detik dianggap basi -> `default`."""
        self.fn, self.every_s, self.max_age, self.default, self.log = fn, every_s, max_age, default, log
        self.last_ms = 0.0            # lama inferensi terakhir (untuk diagnosis)
        self.last_error = None
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._job, self._busy = None, False
        self._result, self._result_t = default, -1e9
        self._last_submit = -1e9
        self._stop = False
        self._thread = threading.Thread(target=self._run, name=name, daemon=True)
        self._thread.start()

    def submit(self, frame, now):
        """Minta pemrosesan bila sudah waktunya dan thread sedang menganggur. Tidak pernah menunggu."""
        if now - self._last_submit < self.every_s:
            return False
        with self._lock:
            if self._job is not None or self._busy:
                return False
            self._job, self._last_submit = (frame, now), now
        self._wake.set()
        return True

    def value(self, now):
        with self._lock:
            return self._result if now - self._result_t <= self.max_age else self.default

    def _run(self):
        while not self._stop:
            self._wake.wait(0.5)
            self._wake.clear()
            with self._lock:
                job, self._job = self._job, None
                self._busy = job is not None
            if job is None:
                continue
            frame, now = job
            t = time.perf_counter()
            try:
                res = self.fn(frame, now)
            except Exception as e:  # noqa: BLE001 - satu inferensi gagal tidak boleh mematikan thread
                if self.last_error is None or str(e) != str(self.last_error):
                    self.log(f"[peringatan] {self._thread.name} gagal sesaat: {e}")
                self.last_error = e
                res = None
            else:
                self.last_error = None
            self.last_ms = (time.perf_counter() - t) * 1000
            with self._lock:
                if res is not None:
                    self._result, self._result_t = res, now
                self._busy = False

    def close(self):
        self._stop = True
        self._wake.set()
        self._thread.join(2.0)
