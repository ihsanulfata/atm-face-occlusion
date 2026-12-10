"""Langkah 4 - Monitor ATM: deteksi penutup wajah + peringatan bertingkat.

Jalankan:  python scripts/run_monitor.py [--cam 0] [--atm ATM-001] [--no-sound] [--perf]
Tombol  :  q keluar | c kalibrasi warna kulit (wajah polos) | x hapus kalibrasi | d debug on/off

Agar mulus: kamera dibaca di thread sendiri, detektor tangan/orang berjalan di latar belakang, dan
video disiarkan ke dashboard sebagai MJPEG. Program TIDAK berhenti diam-diam: alasan berhenti dicetak.
"""
import argparse
import os
import signal
import sys
import time
import traceback
from pathlib import Path

import cv2
import mediapipe as mp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import alerts, roi
from src.alerts import AlertManager
from src.async_probe import AsyncProbe
from src.camera import CameraStream
from src.clock import StrictMs
from src.hands import HandDetector
from src.heuristics import OcclusionHeuristics
from src.live import LivePublisher
from src.models import FACE_LANDMARKER_URL, ensure_model
from src.monitor import Monitor
from src.perf import StageTimer
from src.person import PersonDetector
from src.profiles import DEFAULT, PROFILES, build
from src.stream import MjpegServer

MAX_FRAME_ERRORS = 30    # galat pemrosesan berturut-turut sebelum berhenti
PERF_EVERY_S = 5.0


def largest_face(faces, w, h):
    area = lambda L: (lambda b: (b[2] - b[0]) * (b[3] - b[1]))(roi.face_bbox(L, w, h))  # noqa: E731
    return max(faces, key=area) if faces else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cam", type=int, default=0)
    ap.add_argument("--atm", default="ATM-001")
    ap.add_argument("--no-sound", action="store_true")
    ap.add_argument("--no-person", action="store_true", help="matikan deteksi orang (aturan wajah-hilang)")
    ap.add_argument("--no-hands", action="store_true", help="matikan deteksi tangan")
    ap.add_argument("--no-live", action="store_true", help="jangan siarkan status/frame ke dashboard")
    ap.add_argument("--no-stream", action="store_true", help="matikan siaran video MJPEG (dashboard pakai gambar per detik)")
    ap.add_argument("--stream-port", type=int, default=int(os.environ.get("ATM_STREAM_PORT", "8600")))
    ap.add_argument("--no-mjpg", action="store_true", help="jangan minta format MJPG dari kamera")
    ap.add_argument("--kepekaan", choices=list(PROFILES), default=DEFAULT,
                    help="cepat (bawaan) | seimbang | lama (nilai makalah): kecepatan status naik/turun vs kebal sentuhan sesaat")
    ap.add_argument("--perf", action="store_true", help="cetak waktu per tahap tiap 5 detik (cari penghambat FPS)")
    args = ap.parse_args()

    person = None if args.no_person else PersonDetector.try_create()
    if person is None:
        print("[info] Aturan 'orang ada tetapi wajah tidak terlihat' NONAKTIF (helm penuh tidak terdeteksi).")
    hand_det = None if args.no_hands else HandDetector.try_create()
    if hand_det is None:
        print("[info] Deteksi tangan NONAKTIF (tangan yang menutupi wajah tidak terdeteksi).")
    # detektor lambat berjalan di thread sendiri: loop utama tidak pernah menunggu inferensi
    hands_probe = AsyncProbe(hand_det.detect, hand_det.every_s, max_age=0.5, default=[], name="tangan") if hand_det else None
    person_probe = AsyncProbe(person.detect, person.every_s, max_age=1.5, default=False, name="orang") if person else None

    engine, obs_dt, hidden = build(args.kepekaan)
    print(f"[info] kepekaan: {args.kepekaan}")
    mon = Monitor(OcclusionHeuristics(), engine, hidden, AlertManager(args.atm, sound=not args.no_sound), obs_dt=obs_dt)
    try:
        face_model = ensure_model(FACE_LANDMARKER_URL, "models/face_landmarker.task")
    except RuntimeError as e:
        sys.exit(str(e))
    opts = mp.tasks.vision.FaceLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=face_model),
        running_mode=mp.tasks.vision.RunningMode.VIDEO, num_faces=3)

    cam = CameraStream(args.cam, mjpg=not args.no_mjpg)
    try:
        cam.start()
    except RuntimeError as e:
        sys.exit(str(e))
    stream = None
    if not args.no_stream:
        stream = MjpegServer(port=args.stream_port)
        if stream.start():
            print(f"[siaran] video langsung: http://127.0.0.1:{stream.port}/stream.mjpg")
        else:
            stream = None
    live = None if args.no_live else LivePublisher(every_s=0.5 if stream else 0.2)

    stamp = StrictMs()  # cap waktu MediaPipe harus selalu naik
    interrupted = []
    try:  # Ctrl+C = berhenti rapi (kamera dilepas, tanpa traceback)
        signal.signal(signal.SIGINT, lambda *_: interrupted.append(1))
    except ValueError:  # bukan thread utama
        pass
    show_debug, flash, flash_until = True, "", 0.0
    fps, win_n, win_t = 0.0, 0, time.perf_counter()
    timer, perf_t = StageTimer(), time.perf_counter()
    frame_errors = 0
    reason = "tombol q ditekan"
    with mp.tasks.vision.FaceLandmarker.create_from_options(opts) as landmarker:
        while True:
            if interrupted:
                reason = "Ctrl+C ditekan"
                break
            frame = cam.read(timeout=1.0)
            if frame is None:
                if cam.dead_reason:
                    reason = cam.dead_reason
                    break
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
                continue

            now = time.monotonic()
            try:
                t0 = time.perf_counter()
                h, w = frame.shape[:2]
                mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                res = landmarker.detect_for_video(mp_img, stamp(now))
                lm = largest_face(res.face_landmarks, w, h)
                t1 = time.perf_counter()

                hands, present = [], False
                if hands_probe is not None and lm is not None:   # tangan hanya relevan bila ada wajah
                    hands_probe.submit(frame, now)
                    hands = hands_probe.value(now)
                if person_probe is not None and lm is None:      # orang hanya dicek bila wajah hilang
                    person_probe.submit(frame, now)
                    present = person_probe.value(now)
                state = mon.step(frame, lm, present, now, hands)
                t2 = time.perf_counter()

                view = frame.copy()
                alerts.render(view, state, show_debug)
                cv2.putText(view, f"FPS {fps:.0f} (kamera {cam.capture_fps:.0f})", (view.shape[1] - 190, 27),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
                if now < flash_until:
                    cv2.putText(view, flash, (10, view.shape[0] - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
                if stream is not None:
                    stream.push(view)            # view tidak diubah lagi setelah ini
                if live is not None:
                    live.publish(view, state, args.atm, now)
                t3 = time.perf_counter()
                cv2.imshow("Monitor ATM - tekan q untuk keluar", view)
            except Exception:  # noqa: BLE001  - satu frame bermasalah tidak boleh mematikan seluruh monitor
                frame_errors += 1
                if frame_errors == 1 or frame_errors % 10 == 0:
                    print(f"[galat] pemrosesan frame gagal ({frame_errors}x berturut-turut):")
                    traceback.print_exc()
                if frame_errors >= MAX_FRAME_ERRORS:
                    reason = "galat pemrosesan berulang (lihat jejak galat di atas)"
                    break
                time.sleep(0.03)
                continue
            frame_errors = 0

            key = cv2.waitKey(1) & 0xFF
            t4 = time.perf_counter()
            timer.add(wajah=t1 - t0, olah=t2 - t1, gambar=t3 - t2, tampil=t4 - t3)
            win_n += 1
            if t4 - win_t >= 1.0:   # FPS = jumlah frame per detik nyata (bukan rata-rata 1/dt)
                fps, win_n, win_t = win_n / (t4 - win_t), 0, t4
            if args.perf and t4 - perf_t >= PERF_EVERY_S:
                extra = []
                if hands_probe is not None:
                    extra.append(f"tangan(latar) {hands_probe.last_ms:.0f} ms")
                if person_probe is not None:
                    extra.append(f"orang(latar) {person_probe.last_ms:.0f} ms")
                print(f"[perf] kamera {cam.capture_fps:.0f} fps | proses {fps:.0f} fps | {timer.report()}"
                      + (" | " + " | ".join(extra) if extra else ""))
                timer.reset()
                perf_t = t4

            if key == ord("q"):
                break
            if key == ord("d"):
                show_debug = not show_debug
            if key == ord("c"):
                flash = "Kalibrasi warna kulit TERSIMPAN" if mon.calibrate(frame) else "Kalibrasi gagal: hadap kamera, wajah polos"
                flash_until = now + 2.5
            if key == ord("x"):
                mon.reset_calibration()
                flash, flash_until = "Kalibrasi dihapus", now + 2.5
    cam.stop()
    for probe in (hands_probe, person_probe):
        if probe is not None:
            probe.close()
    if stream is not None:
        stream.stop()
    cv2.destroyAllWindows()
    print(f"[selesai] Monitor berhenti: {reason}.")


if __name__ == "__main__":
    main()
