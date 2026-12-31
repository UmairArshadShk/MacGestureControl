"""The gesture engine: camera -> hand landmarks -> gestures -> Mac actions, on a background thread.

The UI talks to it through a few methods (start, stop, apply_settings, set_preview, resume) and
receives updates through callbacks. Callbacks run on the engine thread; the UI must hop to the
main thread before touching any window.
"""

import os
import sys
import threading
import time
from pathlib import Path

# The app asks for camera permission itself, on the main thread. OpenCV would otherwise try from
# the engine thread, which macOS doesn't allow.
os.environ.setdefault("OPENCV_AVFOUNDATION_SKIP_AUTH", "1")

import cv2  # noqa: E402
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision

import macos
from gestures import Config, GestureDetector

HAND_CONNECTIONS = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8),
                    (5, 9), (9, 10), (10, 11), (11, 12), (9, 13), (13, 14), (14, 15),
                    (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17)]

LABELS = {
    "swipe_left": "Desktop →", "swipe_right": "Desktop ←", "pinch": "Mission Control",
    "volume_up": "Volume +", "volume_down": "Volume −", "play_pause": "Play / Pause",
    "enabled": "Gestures resumed", "disabled": "Gestures paused",
}
HOLD_LABELS = {"thumbs_up": "Volume +", "thumbs_down": "Volume −", "open": "Play / Pause"}
POSE_NAMES = {"point": "Pointing", "peace": "Peace sign", "open": "Open palm", "fist": "Fist",
              "thumbs_up": "Thumbs up", "thumbs_down": "Thumbs down", "other": "Hand"}


def model_path():
    """The hand model: bundled inside the .app, or in ./models when running from source."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    return str(base / "models" / "hand_landmarker.task")


def perform(event, invert):
    left, right = (macos.KEY_LEFT, macos.KEY_RIGHT) if invert else (macos.KEY_RIGHT, macos.KEY_LEFT)
    if event == "swipe_left":
        macos.press_ctrl_direct(left)        # trackpad style: hand moves left -> desktop on the right
    elif event == "swipe_right":
        macos.press_ctrl_direct(right)
    elif event == "pinch":
        macos.press_ctrl_direct(macos.KEY_UP)
    elif event == "volume_up":
        macos.media_key(macos.MEDIA_VOLUME_UP)
    elif event == "volume_down":
        macos.media_key(macos.MEDIA_VOLUME_DOWN)
    elif event == "play_pause":
        macos.media_key(macos.MEDIA_PLAY_PAUSE)


def progress_bar(fraction, width=8):
    filled = int(round(fraction * width))
    return "▮" * filled + "▯" * (width - filled)


def indicator_status(detector, flash_text, flashing):
    """(text, kind) for the floating badge. kind: on | off | event."""
    if flashing:
        return flash_text, "event"
    progress = detector.hold_progress
    if progress and progress[1] >= 0.15 and detector.hold_fired is None:
        pose, frac = progress
        label = ("Pause gestures" if detector.enabled else "Resume gestures") if pose == "peace" \
            else HOLD_LABELS[pose]
        return f"{label}  {progress_bar(frac)}", "on" if detector.enabled else "off"
    if not detector.enabled:
        return "Paused · hold ✌️ to resume", "off"
    return ("Gestures on" if detector.pose else "Gestures on · no hand"), "on"


class GestureEngine:
    def __init__(self, settings, on_event=None, on_status=None, on_frame=None, on_error=None):
        self.settings = settings
        self.on_event = on_event or (lambda event, label: None)
        self.on_status = on_status or (lambda status: None)
        self.on_frame = on_frame or (lambda jpeg_bytes: None)
        self.on_error = on_error or (lambda message: None)
        self.detector = GestureDetector(settings.apply_to(Config()))
        self.preview = False
        self._thread = None
        self._stop = threading.Event()
        self._restart_camera = threading.Event()
        self._lock = threading.Lock()

    # --- Control (call from any thread) -------------------------------------------------------

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        if self.running:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="gesture-engine", daemon=True)
        self._thread.start()

    def stop(self, wait=True):
        self._stop.set()
        if wait and self._thread:
            self._thread.join(timeout=3)
        self._thread = None

    def apply_settings(self, settings):
        with self._lock:
            old_camera = self.settings.camera_index
            self.settings = settings
            settings.apply_to(self.detector.cfg)
        if settings.camera_index != old_camera:
            self._restart_camera.set()

    def set_preview(self, on):
        self.preview = on

    def resume(self):
        """Un-pause (after a peace-sign pause) from the UI."""
        self.detector.enabled = True

    # --- Engine thread --------------------------------------------------------------------------

    def _open_camera(self):
        cap = cv2.VideoCapture(self.settings.camera_index, cv2.CAP_AVFOUNDATION)
        if not cap.isOpened():
            cap.release()
            return None
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        return cap

    def _run(self):
        try:
            landmarker = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=model_path()),
                running_mode=vision.RunningMode.VIDEO,
                num_hands=1,
                min_hand_detection_confidence=0.6,
                min_tracking_confidence=0.5,
            ))
        except Exception as exc:  # missing/corrupt model
            self.on_error(f"Couldn't load the hand-tracking model: {exc}")
            return

        cap = None
        start, last_ts = time.monotonic(), -1
        flash_text, flash_until = "", 0.0
        last_status, last_status_t, last_frame_t = None, 0.0, 0.0
        try:
            while not self._stop.is_set():
                if cap is None or self._restart_camera.is_set():
                    self._restart_camera.clear()
                    if cap is not None:
                        cap.release()
                    cap = self._open_camera()
                    if cap is None:
                        self.on_error("Camera unavailable. Check camera access in System Settings, "
                                      "or close other apps using the camera.")
                        self._stop.wait(2.0)
                        continue
                    self.on_error(None)

                ok, frame = cap.read()
                if not ok:
                    cap.release()
                    cap = None
                    continue
                frame = cv2.flip(frame, 1)
                now = time.monotonic()
                ts = max(int((now - start) * 1000), last_ts + 1)
                last_ts = ts

                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                result = landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts)
                lm = [(p.x, p.y) for p in result.hand_landmarks[0]] if result.hand_landmarks else None
                world = ([(p.x, p.y, p.z) for p in result.hand_world_landmarks[0]]
                         if result.hand_world_landmarks else None)

                with self._lock:
                    event = self.detector.update(lm, now, world)
                    invert = self.settings.invert_swipe
                if event:
                    flash_text, flash_until = LABELS[event], now + 1.0
                    if event not in ("enabled", "disabled"):
                        try:
                            perform(event, invert)
                        except Exception as exc:
                            self.on_error(f"Couldn't perform {LABELS[event]}: {exc}")
                    self.on_event(event, LABELS[event])

                status = self._status(lm, flash_text, now < flash_until)
                if status != last_status or now - last_status_t > 1.0:
                    last_status, last_status_t = status, now
                    self.on_status(status)

                if self.preview and now - last_frame_t >= 1 / 20:
                    last_frame_t = now
                    self.on_frame(self._preview_jpeg(frame, lm))
        finally:
            if cap is not None:
                cap.release()
            landmarker.close()

    def _status(self, lm, flash_text, flashing):
        d = self.detector
        text, kind = indicator_status(d, flash_text, flashing)
        return {
            "paused": not d.enabled,
            "hand": lm is not None,
            "pose": POSE_NAMES.get(d.pose, "") if d.pose else "",
            "indicator_text": text,
            "indicator_kind": kind,
        }

    def _preview_jpeg(self, frame, lm):
        h, w = frame.shape[:2]
        scale = 720 / w
        frame = cv2.resize(frame, (720, int(h * scale)))
        h, w = frame.shape[:2]
        if lm:
            pts = [(int(x * w), int(y * h)) for x, y in lm]
            for a, b in HAND_CONNECTIONS:
                cv2.line(frame, pts[a], pts[b], (255, 255, 255), 2, cv2.LINE_AA)
            for p in pts:
                cv2.circle(frame, p, 4, (255, 170, 40), -1, cv2.LINE_AA)
        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        return buf.tobytes() if ok else b""
