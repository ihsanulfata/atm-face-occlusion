"""Deteksi 'ada orang di depan kamera' (kelas person, EfficientDet-Lite0)."""
import cv2
import mediapipe as mp

from .models import PERSON_DETECTOR_URL, ensure_model


class PersonDetector:
    def __init__(self, model_path="models/efficientdet_lite0.tflite", score=0.4,
                 every_s=0.4, min_height_frac=0.35):
        opts = mp.tasks.vision.ObjectDetectorOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=ensure_model(PERSON_DETECTOR_URL, model_path)),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            score_threshold=score,
            category_allowlist=["person"],
            max_results=3,
        )
        self.det = mp.tasks.vision.ObjectDetector.create_from_options(opts)
        self.every_s, self.min_h = every_s, min_height_frac
        self._t, self._present = -1e9, False

    @classmethod
    def try_create(cls, **kw):
        """Kembalikan None bila model tidak bisa diunduh/dimuat (aturan wajah-hilang dimatikan)."""
        try:
            return cls(**kw)
        except Exception as e:  # noqa: BLE001
            print(f"[peringatan] Detektor orang tidak aktif: {e}")
            return None

    def detect(self, frame_bgr, now):
        """Inferensi langsung (tanpa gerbang waktu); aman dipanggil dari thread lain."""
        h = frame_bgr.shape[0]
        img = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
        res = self.det.detect_for_video(img, int(now * 1000))
        return any(d.bounding_box.height >= self.min_h * h for d in res.detections)

    def present(self, frame_bgr, now):
        if now - self._t < self.every_s:
            return self._present
        self._t = now
        self._present = self.detect(frame_bgr, now)
        return self._present
