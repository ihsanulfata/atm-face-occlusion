"""Langkah 2 - webcam + deteksi wajah + landmark + ROI mata dan hidung-mulut.
Jalankan dari folder root proyek:  python scripts/demo_roi.py
Tombol: q = keluar.
"""
import sys, time
from pathlib import Path

import cv2
import numpy as np
import mediapipe as mp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import roi
from src.models import FACE_LANDMARKER_URL, ensure_model
from src.clock import StrictMs



def main(cam_index=0):
    opts = mp.tasks.vision.FaceLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=ensure_model(FACE_LANDMARKER_URL, "models/face_landmarker.task")),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_faces=3,  # ambil beberapa wajah lalu pilih yang terbesar
    )
    cap = cv2.VideoCapture(cam_index, cv2.CAP_DSHOW) if sys.platform == "win32" else cv2.VideoCapture(cam_index)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    if not cap.isOpened():
        sys.exit("Kamera tidak bisa dibuka. Coba ganti cam_index (0, 1, 2).")

    t_prev, fps = time.time(), 0.0
    stamp = StrictMs()  # cap waktu MediaPipe harus selalu naik
    with mp.tasks.vision.FaceLandmarker.create_from_options(opts) as landmarker:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("[kamera] gagal membaca frame, demo berhenti.")
                break
            h, w = frame.shape[:2]
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            res = landmarker.detect_for_video(mp_img, stamp(time.monotonic()))

            info = "Tidak ada wajah"
            if res.face_landmarks:
                # pilih wajah dengan kotak terbesar = pengguna aktif
                lm = max(res.face_landmarks,
                         key=lambda L: (lambda b: (b[2] - b[0]) * (b[3] - b[1]))(roi.face_bbox(L, w, h)))
                fx0, fy0, fx1, fy1 = roi.face_bbox(lm, w, h)
                eb, mb = roi.eye_box(lm, w, h), roi.nose_mouth_box(lm, w, h)
                cv2.rectangle(frame, (int(fx0), int(fy0)), (int(fx1), int(fy1)), (0, 200, 0), 1)
                cv2.rectangle(frame, eb[:2], eb[2:], (255, 200, 0), 2)    # ROI mata
                cv2.rectangle(frame, mb[:2], mb[2:], (255, 0, 255), 2)    # ROI hidung-mulut
                for i in roi.EYE_IDX + roi.LIPS_IDX + roi.NOSE_MOUTH_EXTRA:
                    cv2.circle(frame, (int(lm[i].x * w), int(lm[i].y * h)), 1, (0, 255, 255), -1)
                info = f"lebar wajah={fx1 - fx0:.0f}px  yaw~{roi.yaw_proxy(lm, w, h):+.2f}"
                ce, cm = roi.crop(frame, eb, roi.EYE_SIZE), roi.crop(frame, mb, roi.MOUTH_SIZE)
                if ce is not None and cm is not None:
                    cv2.imshow("ROI mata (128x64)", ce)
                    cv2.imshow("ROI hidung-mulut (96x96)", cm)

            now = time.time(); fps = 0.9 * fps + 0.1 / max(now - t_prev, 1e-6); t_prev = now
            cv2.putText(frame, f"FPS {fps:.1f} | {info}", (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 2)
            cv2.imshow("Demo ROI - tekan q untuk keluar", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
