"""Air writing: write letters in the air with your index finger and turn them into text.

  Point with your index finger -> pen down (ink follows your fingertip)
  Any other pose / no hand     -> pen up
  Pause with the pen up        -> the letter is recognized and added to the text

Keys (with the camera window focused):
  Space      add a space             Backspace  clear ink, or delete the last letter
  Enter      copy text to clipboard  Tab        teach mode on/off
  Esc        quit
  In teach mode: press a letter/digit key, then write it; each example is saved and improves
  recognition of your handwriting (templates/user_templates.json).

Run:  .venv/bin/python air_write.py
      .venv/bin/python air_write.py --pen pinch   # pen down = thumb and index tips together
"""

import argparse
import subprocess
import time

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision

from app import HAND_CONNECTIONS, ensure_model
from gestures import hand_size, is_pointing
from ink import InkTracker, PointFilter
from recognizer import Recognizer

KEY_ESC, KEY_TAB, KEY_ENTER, KEY_SPACE = 27, 9, 13, 32
KEY_BACKSPACE = (8, 127)

INK_DONE = (255, 200, 0)      # BGR colours
INK_LIVE = (0, 255, 255)
PEN_DOWN = (0, 220, 0)
PEN_UP = (0, 0, 255)


class PinchPen:
    """Pen down while thumb tip and index tip touch. Hysteresis so it doesn't flicker."""

    def __init__(self, down=0.25, up=0.40):
        self.down_at, self.up_at, self.is_down = down, up, False

    def __call__(self, lm):
        gap = ((lm[4][0] - lm[8][0]) ** 2 + (lm[4][1] - lm[8][1]) ** 2) ** 0.5 / hand_size(lm)
        self.is_down = gap < (self.up_at if self.is_down else self.down_at)
        return self.is_down


def draw_text_panel(frame, text, line2, color=(255, 255, 255)):
    h, w = frame.shape[:2]
    cv2.rectangle(frame, (0, h - 90), (w, h), (0, 0, 0), -1)
    shown = text[-40:] + "_"
    cv2.putText(frame, shown, (16, h - 45), cv2.FONT_HERSHEY_SIMPLEX, 1.3, color, 3)
    cv2.putText(frame, line2, (16, h - 14), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (180, 180, 180), 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--camera", type=int, default=0, help="camera index (default 0)")
    ap.add_argument("--pen", choices=["point", "pinch"], default="point",
                    help="pen-down pose: point = index finger up (default), pinch = thumb+index touching")
    ap.add_argument("--no-builtin", action="store_true", help="only use letters you taught (teach mode)")
    args = ap.parse_args()

    recognizer = Recognizer(use_builtin=not args.no_builtin)
    ink = InkTracker()
    smooth = PointFilter(min_cutoff=2.0, beta=0.02)
    pinch_pen = PinchPen()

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

    text = ""
    teach, teach_label = False, None
    message, message_until = "", 0.0
    start, last_ts = time.monotonic(), -1
    print(__doc__)

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                continue
            frame = cv2.flip(frame, 1)
            h, w = frame.shape[:2]
            now = time.monotonic()
            ts = max(int((now - start) * 1000), last_ts + 1)
            last_ts = ts

            result = landmarker.detect_for_video(
                mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), ts)
            lm = [(p.x, p.y) for p in result.hand_landmarks[0]] if result.hand_landmarks else None

            # --- Pen position and state -------------------------------------------------
            pen_pt, pen_raw = None, False
            if lm:
                if args.pen == "pinch":
                    pen_raw = pinch_pen(lm)
                    raw = ((lm[4][0] + lm[8][0]) / 2 * w, (lm[4][1] + lm[8][1]) / 2 * h)
                else:
                    pen_raw = is_pointing(lm)
                    raw = (lm[8][0] * w, lm[8][1] * h)
                pen_pt = smooth(raw, now)
            else:
                smooth.reset()

            letter = ink.update(pen_raw, pen_pt, now)

            # --- A letter was finished ----------------------------------------------------
            if letter:
                if teach:
                    if teach_label:
                        recognizer.add_template(teach_label, letter)
                        n = recognizer.count_user(teach_label)
                        message = f"saved example #{n} of '{teach_label}'"
                    else:
                        message = "teach mode: press the letter key first, then write it"
                else:
                    results = recognizer.recognize(letter)
                    if results:
                        text += results[0][0]
                        alts = "  ".join(f"{l} {d:.2f}" for l, d in results)
                        message = f"read '{results[0][0]}'   (best matches: {alts})"
                        print(f"{results[0][0]}   [{alts}]")
                message_until = now + 2.5

            # --- Draw ----------------------------------------------------------------------
            frame = cv2.addWeighted(frame, 0.6, frame * 0, 0.4, 0)   # dim the camera image
            if lm:
                pts = [(int(x * w), int(y * h)) for x, y in lm]
                for a, b in HAND_CONNECTIONS:
                    cv2.line(frame, pts[a], pts[b], (120, 120, 120), 1)
            for i, stroke in enumerate(ink.ink):
                live = bool(ink.current) and i == len(ink.ink) - 1
                if len(stroke) > 1:
                    poly = [tuple(map(int, p)) for p in stroke]
                    for a, b in zip(poly, poly[1:]):
                        cv2.line(frame, a, b, INK_LIVE if live else INK_DONE, 6, cv2.LINE_AA)
            if pen_pt:
                cv2.circle(frame, tuple(map(int, pen_pt)), 9, PEN_DOWN if ink.pen else PEN_UP, -1)

            mode = "TEACH" if teach else "WRITE"
            status = f"{mode}  pen {'DOWN' if ink.pen else 'up'}"
            if teach:
                status += f"   letter: {teach_label or '(press a key)'}"
                if teach_label:
                    status += f"  ({recognizer.count_user(teach_label)} saved)"
            cv2.putText(frame, status, (16, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.9,
                        (0, 200, 255) if teach else (0, 255, 0), 2)
            hint = message if now < message_until else \
                "Space=space  Backspace=delete  Enter=copy  Tab=teach  Esc=quit"
            draw_text_panel(frame, text, hint)
            cv2.imshow("Air Writing", frame)

            # --- Keys ----------------------------------------------------------------------
            key = cv2.waitKey(1) & 0xFF
            if key == 255:
                continue
            if key == KEY_ESC:
                break
            elif key == KEY_TAB:
                teach, teach_label = not teach, None
                ink.clear()
            elif key == KEY_SPACE:
                text += " "
            elif key in KEY_BACKSPACE:
                if ink.ink:
                    ink.clear()
                else:
                    text = text[:-1]
            elif key == KEY_ENTER:
                subprocess.run(["pbcopy"], input=text.encode(), check=False)
                print(f"Copied: {text}")
                message, message_until = "copied to clipboard", now + 2.0
                text = ""
            elif teach and chr(key).isalnum():
                teach_label = chr(key).upper()
                ink.clear()
    except KeyboardInterrupt:
        pass
    finally:
        if text:
            print(f"Text: {text}")
        cap.release()
        cv2.destroyAllWindows()
        landmarker.close()


if __name__ == "__main__":
    main()
