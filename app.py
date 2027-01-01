"""Control your Mac with hand gestures from the webcam.

  Point index finger, flick left/right -> switch desktop (Ctrl+Right / Ctrl+Left)
  Pinch all five fingertips            -> Mission Control (Ctrl+Up), pinch again to close
  Thumbs up / down, held               -> volume up / down (keeps going while held)
  Open palm held still for 1 s         -> play / pause
  Peace sign (2 fingers) held for 1 s  -> gesture control off / on

Run:  .venv/bin/python app.py            (press q in the preview window to quit)
      .venv/bin/python app.py --dry-run  (only print gestures, don't control the Mac)
"""

import argparse
import csv
import sys
import time
import urllib.request
from pathlib import Path

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision

import macos
from gestures import Config, GestureDetector

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
             "hand_landmarker/float16/latest/hand_landmarker.task")
MODEL_PATH = Path(__file__).parent / "models" / "hand_landmarker.task"
WINDOW = "Gesture Control"

HAND_CONNECTIONS = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8),
                    (5, 9), (9, 10), (10, 11), (11, 12), (9, 13), (13, 14), (14, 15),
                    (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17)]

LABELS = {
    "swipe_left": "Desktop →", "swipe_right": "Desktop ←", "pinch": "Mission Control",
    "volume_up": "Volume +", "volume_down": "Volume −", "play_pause": "Play / Pause",
    "enabled": "Gestures on", "disabled": "Gestures off",
}
HOLD_LABELS = {"thumbs_up": "Volume +", "thumbs_down": "Volume −", "open": "Play / Pause",
               "peace": "Gestures on/off"}


def ensure_model():
    """Path of the hand model, downloaded on first use. It gets its real name only once it is complete,
    so an interrupted download never leaves a broken model behind."""
    if not MODEL_PATH.exists():
        MODEL_PATH.parent.mkdir(exist_ok=True)
        print(f"Downloading hand model to {MODEL_PATH} ...")
        part = MODEL_PATH.with_suffix(".part")
        for attempts_left in (2, 1, 0):
            try:
                urllib.request.urlretrieve(MODEL_URL, part)
                break
            except OSError as exc:            # no connection, dropped, or cut short
                if not attempts_left:
                    sys.exit(f"Couldn't download the hand model: {exc}\nCheck your connection and try again.")
                print("Download interrupted, trying again ...")
        part.replace(MODEL_PATH)
    return str(MODEL_PATH)


def perform(event, invert):
    """Do the Mac action for a gesture event."""
    left, right = (macos.KEY_LEFT, macos.KEY_RIGHT) if invert else (macos.KEY_RIGHT, macos.KEY_LEFT)
    if event == "swipe_left":
        macos.press_ctrl(left)       # trackpad style: hand moves left -> desktop on the right
    elif event == "swipe_right":
        macos.press_ctrl(right)
    elif event == "pinch":
        macos.press_ctrl(macos.KEY_UP)
    elif event == "volume_up":
        macos.media_key(macos.MEDIA_VOLUME_UP)
    elif event == "volume_down":
        macos.media_key(macos.MEDIA_VOLUME_DOWN)
    elif event == "play_pause":
        macos.media_key(macos.MEDIA_PLAY_PAUSE)


def status(detector, flash_text, flashing):
    """Text and colour for the floating indicator."""
    if flashing:
        return flash_text, "event"
    progress = detector.hold_progress
    if progress and progress[1] >= 0.15 and detector.hold_fired is None:
        from indicator import progress_bar
        pose, frac = progress
        label = HOLD_LABELS[pose]
        if pose == "peace":
            label = "Gestures off" if detector.enabled else "Gestures on"
        return f"{label}  {progress_bar(frac)}", "on" if detector.enabled else "off"
    if not detector.enabled:
        return "Gestures off · hold ✌️ to turn on", "off"
    return ("Gestures on" if detector.pose else "Gestures on · no hand"), "on"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--camera", type=int, default=0, help="camera index (default 0)")
    ap.add_argument("--dry-run", action="store_true", help="detect gestures but don't control the Mac")
    ap.add_argument("--invert", action="store_true",
                    help="hand moves right -> go to the desktop on the right (default is trackpad-style)")
    ap.add_argument("--no-preview", action="store_true", help="run without the camera window (Ctrl+C to quit)")
    ap.add_argument("--no-indicator", action="store_true", help="don't show the floating status badge")
    ap.add_argument("--log", metavar="CSV", help="save every frame's measurements to this CSV file for tuning")
    args = ap.parse_args()

    landmarker = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=ensure_model()),
        running_mode=vision.RunningMode.VIDEO,
        num_hands=1,
        min_hand_detection_confidence=0.6,
        min_tracking_confidence=0.5,
    ))

    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        raise SystemExit("Could not open the camera. Allow camera access for your terminal app in "
                         "System Settings > Privacy & Security > Camera, then try again.")

    if not args.no_preview:
        cv2.namedWindow(WINDOW)          # creates the Cocoa app the indicator will share
    indicator = None
    if not args.no_indicator:
        from indicator import Indicator
        indicator = Indicator(own_app=args.no_preview)

    detector = GestureDetector(Config())
    start = time.monotonic()
    last_ts = -1
    flash_text, flash_until, flash_event = "", 0.0, ""
    log_file = open(args.log, "w", newline="") if args.log else None
    log = csv.writer(log_file) if log_file else None
    if log:
        log.writerow(["time_s", "pose", "spread", "reach", "fingers_up", "state", "event"])
    print(__doc__)

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                continue
            frame = cv2.flip(frame, 1)  # mirror so your left is the screen's left
            now = time.monotonic()
            ts = max(int((now - start) * 1000), last_ts + 1)  # must strictly increase
            last_ts = ts

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            result = landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts)
            lm = [(p.x, p.y) for p in result.hand_landmarks[0]] if result.hand_landmarks else None
            world = ([(p.x, p.y, p.z) for p in result.hand_world_landmarks[0]]
                     if result.hand_world_landmarks else None)

            event = detector.update(lm, now, world)
            if event:
                flash_text, flash_until, flash_event = LABELS[event], now + 1.0, event
                print(f"{event:12s} -> {LABELS[event]}")
                if not args.dry_run:
                    perform(event, args.invert)

            if indicator:
                indicator.set(*status(detector, flash_text, now < flash_until))
                if args.no_preview:
                    indicator.pump()

            if log:
                m = detector.metrics
                log.writerow([f"{now - start:.3f}", m.get("pose", ""),
                              f"{m['spread']:.3f}" if m else "", f"{m['reach']:.3f}" if m else "",
                              m.get("up", ""), detector.state, event or ""])

            if args.no_preview:
                continue

            h, w = frame.shape[:2]
            if lm:
                pts = [(int(x * w), int(y * h)) for x, y in lm]
                for a, b in HAND_CONNECTIONS:
                    cv2.line(frame, pts[a], pts[b], (255, 255, 255), 2)
                for p in pts:
                    cv2.circle(frame, p, 4, (0, 200, 255), -1)
            cv2.putText(frame, detector.state, (16, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2)
            if lm:
                cv2.putText(frame, detector.debug, (16, 68), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)
            if now < flash_until:
                cv2.putText(frame, flash_event.replace("_", " "), (16, h - 24), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 255, 255), 3)
            cv2.imshow(WINDOW, frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    except KeyboardInterrupt:
        pass
    finally:
        if log_file:
            log_file.close()
            print(f"Saved measurements to {args.log}")
        if indicator:
            indicator.close()
        cap.release()
        cv2.destroyAllWindows()
        landmarker.close()


if __name__ == "__main__":
    main()
