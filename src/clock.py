"""Cap waktu untuk MediaPipe mode VIDEO."""


class StrictMs:
    """Ubah detik menjadi milidetik bulat yang SELALU naik.

    MediaPipe (mode VIDEO) melempar galat bila cap waktu sama dengan atau lebih kecil dari
    panggilan sebelumnya. Di Windows + Python 3.12, time.monotonic() hanya beresolusi ~15,6 ms,
    sehingga dua frame berurutan bisa mendapat milidetik yang sama dan program langsung mati.
    """

    def __init__(self):
        self._last = -1

    def __call__(self, seconds):
        ms = int(seconds * 1000)
        if ms <= self._last:
            ms = self._last + 1
        self._last = ms
        return ms
