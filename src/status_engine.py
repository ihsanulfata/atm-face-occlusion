"""Mesin status bertingkat dan pelacak 'wajah tidak terlihat'."""
from collections import deque

NORMAL, WASPADA, SIAGA, TIDAK_DINILAI = "NORMAL", "WASPADA", "SIAGA", "TIDAK_DINILAI"


class StatusEngine:
    """Status dari jumlah area tertutup (N) dengan temporal smoothing + histeresis.

    N = 0 -> NORMAL, N = 1 -> WASPADA, N >= 2 -> SIAGA.
    Status naik bila kondisi itu muncul pada >= k dari m pengamatan terakhir;
    turun ke NORMAL hanya bila kondisi 'tertutup' tinggal <= m - k pengamatan.
    """

    def __init__(self, m=15, k=10):
        assert k > m // 2, "k harus lebih dari setengah m agar histeresis bermakna"
        self.m, self.k = m, k
        self.window = deque(maxlen=m)
        self.status = NORMAL

    def update(self, n_tertutup, now=None):
        """`now` diterima agar seragam dengan TimedStatusEngine (di sini diabaikan: penghalus berbasis jumlah)."""
        self.window.append(int(n_tertutup))
        siaga = sum(x >= 2 for x in self.window)
        waspada = sum(x >= 1 for x in self.window)
        if siaga >= self.k:
            self.status = SIAGA
        elif waspada >= self.k:
            self.status = WASPADA
        elif waspada <= self.m - self.k:
            self.status = NORMAL
        return self.status

    def reset(self):
        self.window.clear()
        self.status = NORMAL


class TimedStatusEngine:
    """Penghalus berbasis WAKTU: latensi tetap (detik) berapa pun FPS-nya.

    Menghitung lama (detik) kondisi 'tertutup' dalam `window_s` detik terakhir:
      t1 = lama N >= 1, t2 = lama N >= 2.
    SIAGA   : t2 >= siaga_s            (bertahan selama t2 >= siaga_s/2, supaya tidak berkedip)
    WASPADA : t1 >= on_s
    NORMAL  : tidak ada pengamatan 'tertutup' selama clear_s detik.
    Sentuhan sesaat (tangan lewat) yang lebih singkat dari on_s tidak memicu apa pun.
    """

    def __init__(self, window_s=1.2, on_s=0.30, siaga_s=0.60, clear_s=0.40, max_gap_s=0.25):
        assert 0 < on_s < siaga_s <= window_s, "perlu 0 < on_s < siaga_s <= window_s"
        self.window_s, self.on_s, self.siaga_s, self.clear_s, self.max_gap_s = window_s, on_s, siaga_s, clear_s, max_gap_s
        self.siaga_off_s = siaga_s / 2
        self.samples = deque()
        self._last_cover = None
        self.status = NORMAL

    def _durations(self, now):
        """(t1, t2): lama dalam jendela. Tiap pengamatan mewakili selang sebelumnya (maks max_gap_s,
        agar jeda panjang tanpa pengamatan tidak dihitung sebagai 'tertutup')."""
        lo, t1, t2, prev = now - self.window_s, 0.0, 0.0, None
        for t, n in self.samples:
            if prev is not None:
                w = min(t - prev, self.max_gap_s)
                eff = max(0.0, min(t, now) - max(t - w, lo))
                t1 += eff * (n >= 1)
                t2 += eff * (n >= 2)
            prev = t
        return t1, t2

    def update(self, n_tertutup, now):
        n = int(n_tertutup)
        self.samples.append((now, n))
        while self.samples and self.samples[0][0] < now - self.window_s - self.max_gap_s:
            self.samples.popleft()
        if n >= 1:
            self._last_cover = now
        t1, t2 = self._durations(now)
        if self._last_cover is None or now - self._last_cover >= self.clear_s:
            self.status = NORMAL
        elif t2 >= self.siaga_s or (self.status == SIAGA and t2 >= self.siaga_off_s):
            self.status = SIAGA
        elif t1 >= self.on_s:
            self.status = WASPADA
        elif self.status == SIAGA:
            self.status = WASPADA
        return self.status

    def reset(self):
        self.samples.clear()
        self._last_cover = None
        self.status = NORMAL


class HiddenFaceTracker:
    """Ada orang di depan kamera tetapi wajah tidak ditemukan.

    Penyebab: helm penuh, kupluk ninja, kain menutup semua, atau membelakangi kamera.
    Keluaran setara 'N': 0 = belum cukup lama, 1 = waspada, 2 = siaga.
    Catatan: pengguna yang menunduk melihat keypad juga bisa memicu ini sebentar,
    karena itu ada jeda (warn_s, alert_s) sebelum status naik.
    """

    def __init__(self, warn_s=2.0, alert_s=6.0):
        self.warn_s, self.alert_s = warn_s, alert_s
        self.since = None

    def update(self, face_found, person_present, now):
        if face_found or not person_present:
            self.since = None
            return 0
        if self.since is None:
            self.since = now
        dt = now - self.since
        if dt >= self.alert_s:
            return 2
        if dt >= self.warn_s:
            return 1
        return 0

    def elapsed(self, now):
        return 0.0 if self.since is None else now - self.since
