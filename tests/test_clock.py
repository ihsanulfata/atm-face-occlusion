import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.clock import StrictMs


def test_selalu_naik_walau_waktu_sama_atau_mundur():
    t = StrictMs()
    out = [t(1.0), t(1.0), t(1.0004), t(0.9)]
    assert out == [1000, 1001, 1002, 1003]


def test_mengikuti_waktu_nyata_bila_sudah_naik():
    t = StrictMs()
    assert [t(1.0), t(1.033), t(1.066)] == [1000, 1033, 1066]
