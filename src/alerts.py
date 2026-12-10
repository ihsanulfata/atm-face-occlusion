"""Peringatan: banner di layar, bunyi, snapshot, dan catatan SQLite."""
import threading
from datetime import datetime
from pathlib import Path

import cv2

from . import storage
from .status_engine import NORMAL, SIAGA, TIDAK_DINILAI, WASPADA

COLORS = {NORMAL: (60, 170, 60), WASPADA: (0, 200, 255), SIAGA: (40, 40, 220), TIDAK_DINILAI: (120, 120, 120)}  # BGR
LABEL = {NORMAL: "NORMAL", WASPADA: "WASPADA", SIAGA: "SIAGA", TIDAK_DINILAI: "TIDAK DINILAI"}


def beep():
    def _run():
        try:
            import winsound
            for _ in range(3):
                winsound.Beep(1200, 250)
        except ImportError:
            print("\a", end="", flush=True)
    threading.Thread(target=_run, daemon=True).start()


SHORT = {"kacamata hitam": "kacamata hitam", "masker/penutup mulut": "masker / penutup mulut",
         "penutup dahi-pipi (kupluk/helm)": "kupluk / helm / penutup kepala",
         "tangan menutupi mata": "tangan dari mata", "tangan menutupi mulut-hidung": "tangan dari mulut/hidung"}
HIDDEN = "wajah tidak terlihat"


def instruction(status, reasons):
    """Teks permintaan untuk PENGGUNA ATM (bukan untuk petugas). Kosong bila tidak perlu."""
    if status not in (WASPADA, SIAGA) or not reasons:
        return []
    if reasons == [HIDDEN]:
        return ["WAJAH ANDA TIDAK TERLIHAT", "Mohon hadap kamera dan buka penutup wajah"]
    return ["MOHON LEPAS PENUTUP WAJAH ANDA", ", ".join(SHORT.get(r, r) for r in reasons)]


def draw_prompt(frame, lines, status):
    """Kotak permintaan besar di bagian bawah layar."""
    h, w = frame.shape[:2]
    color = COLORS[status]
    fg = (0, 0, 0) if status == WASPADA else (255, 255, 255)
    box_h = 34 + 30 * (len(lines) - 1) + 16
    y0 = h - box_h - 12
    overlay = frame.copy()
    cv2.rectangle(overlay, (12, y0), (w - 12, y0 + box_h), color, -1)
    cv2.addWeighted(overlay, 0.88, frame, 0.12, 0, frame)
    for i, text in enumerate(lines):
        scale = 0.85 if i == 0 else 0.6
        while scale > 0.3 and cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, 2)[0][0] > w - 50:
            scale -= 0.05
        tw = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, 2)[0][0]
        cv2.putText(frame, text, ((w - tw) // 2, y0 + 30 + 28 * i), cv2.FONT_HERSHEY_SIMPLEX, scale, fg, 2, cv2.LINE_AA)


def draw_banner(frame, status, reasons, debug_lines=()):
    h, w = frame.shape[:2]
    color = COLORS[status]
    if status in (WASPADA, SIAGA):
        cv2.rectangle(frame, (0, 0), (w - 1, h - 1), color, 8)
    cv2.rectangle(frame, (0, 0), (w, 40), color, -1)
    text = LABEL[status] + (": " + ", ".join(reasons) if reasons else "")
    fg = (0, 0, 0) if status == WASPADA else (255, 255, 255)
    cv2.putText(frame, text, (10, 27), cv2.FONT_HERSHEY_SIMPLEX, 0.65, fg, 2, cv2.LINE_AA)
    for i, line in enumerate(debug_lines):
        cv2.putText(frame, line, (10, 60 + 18 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 0), 1, cv2.LINE_AA)


class AlertManager:
    """Memicu tindakan saat status BERUBAH ke WASPADA/SIAGA (bukan tiap frame)."""

    def __init__(self, atm_kode="ATM-001", snapshot_dir="snapshots", db_path="data/atm.db",
                 sound=True, cooldown_s=10.0):
        self.atm, self.sound, self.cooldown = atm_kode, sound, cooldown_s
        self.snap_dir = Path(snapshot_dir)
        self.snap_dir.mkdir(parents=True, exist_ok=True)
        self.con = storage.connect(db_path)
        self.prev = NORMAL
        self._last_siaga = -1e9

    def on_status(self, status, areas, scores, annotated_frame, now):
        """Panggil tiap pengamatan. Mengembalikan teks peringatan bila ada tindakan baru."""
        msg = None
        if status != self.prev and status in (WASPADA, SIAGA):
            path = None
            if status == SIAGA and now - self._last_siaga >= self.cooldown:
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                path = str(self.snap_dir / f"{stamp}_{status}_{self.atm}.jpg")
                if callable(annotated_frame):  # frame beranotasi dibuat malas oleh Monitor
                    annotated_frame = annotated_frame()
                cv2.imwrite(path, annotated_frame)
                self._last_siaga = now
                if self.sound:
                    beep()
            storage.insert_event(self.con, self.atm, status, areas, scores, path)
            msg = f"[{status}] {self.atm}: {', '.join(areas) or '-'}" + (f" | snapshot: {path}" if path else "")
            print(msg)
        self.prev = status
        return msg


def render(frame, state, show_debug=True):
    """Gambar kotak ROI, banner status, dan baris debug berdasarkan `state` dari Monitor."""
    for _name, box, flagged in state.get("boxes", []):
        cv2.rectangle(frame, box[:2], box[2:], (40, 40, 220) if flagged else (60, 200, 60), 2)
    debug = []
    f = state.get("feats")
    if show_debug and f:
        debug.append(f"mata CV={f['eye_cv']:.2f} p={f['p_mata']:.2f} | mulut kulit={f['mouth_skin']:.2f} p={f['p_mulut']:.2f}")
        debug.append(f"atas kulit={f['upper_skin']:.2f} p={f['p_atas']:.2f} | cahaya={f['frame_luma']:.0f} | "
                     + ("terkalibrasi" if state.get("calibrated") else "warna kulit default"))
    if show_debug and f and "tangan_mulut" in f:
        debug.append(f"tangan: menutupi mulut={f['tangan_mulut']:.2f} mata={f['tangan_mata']:.2f} (batas 0.30)")
    if show_debug and state.get("hidden_s", 0) > 0:
        debug.append(f"wajah tidak terlihat {state['hidden_s']:.1f} dtk (orang terdeteksi)")
    draw_banner(frame, state["status"], state["reasons"], debug)
    lines = instruction(state["status"], state["reasons"])
    if lines:
        draw_prompt(frame, lines, state["status"])
    return frame
