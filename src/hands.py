"""Deteksi tangan (MediaPipe Hand Landmarker) untuk mengenali tangan yang menutupi wajah."""
import cv2
import mediapipe as mp

from .models import HAND_LANDMARKER_URL, ensure_model


class HandDetector:
    def __init__(self, model_path="models/hand_landmarker.task", every_s=0.1, num_hands=2):
        opts = mp.tasks.vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=ensure_model(HAND_LANDMARKER_URL, model_path)),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_hands=num_hands,
            min_hand_detection_confidence=0.5,
        )
        self.det = mp.tasks.vision.HandLandmarker.create_from_options(opts)
        self.every_s = every_s
        self._t, self._boxes = -1e9, []

    @classmethod
    def try_create(cls, **kw):
        """Kembalikan None bila model tidak bisa diunduh/dimuat (deteksi tangan dimatikan)."""
        try:
            return cls(**kw)
        except Exception as e:  # noqa: BLE001
            print(f"[peringatan] Deteksi tangan tidak aktif: {e}")
            return None

    def detect(self, frame_bgr, now):
        """Inferensi langsung (tanpa gerbang waktu); aman dipanggil dari thread lain."""
        h, w = frame_bgr.shape[:2]
        img = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
        res = self.det.detect_for_video(img, int(now * 1000))
        boxes = []
        for hand in res.hand_landmarks:
            xs, ys = [p.x * w for p in hand], [p.y * h for p in hand]
            boxes.append((min(xs), min(ys), max(xs), max(ys)))
        return boxes

    def boxes(self, frame_bgr, now):
        """Daftar kotak tangan (x0, y0, x1, y1) dalam piksel; diperbarui tiap `every_s` detik."""
        if now - self._t < self.every_s:
            return self._boxes
        self._t = now
        self._boxes = self.detect(frame_bgr, now)
        return self._boxes
