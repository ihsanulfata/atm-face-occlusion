"""Unduh berkas model bila belum ada (aman terhadap unduhan yang terputus)."""
import os
import time
import urllib.request
from pathlib import Path

FACE_LANDMARKER_URL = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/"
                       "face_landmarker/float16/latest/face_landmarker.task")
PERSON_DETECTOR_URL = ("https://storage.googleapis.com/mediapipe-models/object_detector/"
                       "efficientdet_lite0/float16/latest/efficientdet_lite0.tflite")
HAND_LANDMARKER_URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
                       "hand_landmarker/float16/latest/hand_landmarker.task")

MIN_BYTES = 100_000   # semua model > 3 MB; berkas lebih kecil = terpotong atau halaman galat


def ensure_model(url, path, min_bytes=MIN_BYTES, retries=3, wait_s=1.0):
    """Kembalikan jalur model; unduh bila belum ada atau rusak.

    Diunduh ke berkas sementara (.part) lalu dipindah hanya bila lengkap, sehingga koneksi putus di tengah jalan
    tidak meninggalkan model separuh yang dianggap valid selamanya. RuntimeError berpesan jelas bila tetap gagal.
    """
    path = Path(path)
    if path.exists() and path.stat().st_size >= min_bytes:
        return str(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    last = None
    for attempt in range(1, retries + 1):
        try:
            print(f"Mengunduh {path.name} (percobaan {attempt}/{retries}) ...")
            urllib.request.urlretrieve(url, tmp)
            if tmp.stat().st_size < min_bytes:
                raise OSError(f"berkas terunduh terlalu kecil ({tmp.stat().st_size} byte)")
            os.replace(tmp, path)
            return str(path)
        except OSError as e:  # URLError dan galat jaringan lain adalah turunan OSError
            last = e
            tmp.unlink(missing_ok=True)
            if attempt < retries:
                time.sleep(wait_s * attempt)
    raise RuntimeError(f"Gagal mengunduh {path.name}: {last}. Periksa koneksi internet lalu jalankan lagi, "
                       f"atau unduh manual dari {url} dan simpan sebagai {path}.")
