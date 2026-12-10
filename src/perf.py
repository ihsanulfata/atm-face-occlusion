"""Pengukur waktu per tahap untuk mencari penghambat FPS."""


class StageTimer:
    def __init__(self):
        self.reset()

    def reset(self):
        self._sum, self._n = {}, 0

    def add(self, **stages_s):
        for k, v in stages_s.items():
            self._sum[k] = self._sum.get(k, 0.0) + v
        self._n += 1

    def report(self):
        """Teks rata-rata ms per frame; None bila belum ada data."""
        if not self._n:
            return None
        return " | ".join(f"{k} {v / self._n * 1000:.0f} ms" for k, v in self._sum.items())
