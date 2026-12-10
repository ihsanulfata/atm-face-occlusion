"""Profil kepekaan: seberapa cepat status naik/turun (latensi) vs seberapa kebal terhadap sentuhan sesaat.

    cepat    (bawaan) WASPADA ~0,3 dtk, SIAGA ~0,6 dtk, normal ~0,4 dtk; helm: waspada ~1,3 dtk, siaga ~4,6 dtk
    seimbang          WASPADA ~0,5 dtk, SIAGA ~0,9 dtk, normal ~0,7 dtk; helm: waspada ~2,0 dtk, siaga ~6 dtk
    lama              nilai awal makalah (10 dari 15 pengamatan @10 Hz; helm 2/6 dtk)
"""
from .status_engine import HiddenFaceTracker, StatusEngine, TimedStatusEngine

PROFILES = {
    "cepat": dict(engine=lambda: TimedStatusEngine(window_s=1.2, on_s=0.30, siaga_s=0.60, clear_s=0.40),
                  obs_dt=0.0, hidden=(1.0, 4.0)),
    "seimbang": dict(engine=lambda: TimedStatusEngine(window_s=1.5, on_s=0.50, siaga_s=0.90, clear_s=0.70),
                     obs_dt=0.0, hidden=(1.5, 5.0)),
    "lama": dict(engine=lambda: StatusEngine(m=15, k=10), obs_dt=0.1, hidden=(2.0, 6.0)),
}
DEFAULT = "cepat"


def build(name=DEFAULT):
    """(engine, obs_dt, HiddenFaceTracker) baru untuk profil `name`."""
    p = PROFILES[name]
    return p["engine"](), p["obs_dt"], HiddenFaceTracker(*p["hidden"])
