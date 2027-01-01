# Gesture Control

Control your Mac with hand gestures from the MacBook webcam. Runs as a menu bar app; everything is
processed on your Mac and video is never stored or sent anywhere.

## Install the app
You need a Mac with Apple silicon (M1 or later), macOS 13 or later, and Python 3.12
(`brew install python@3.12`).

```bash
git clone https://github.com/UmairArshadShk/MacGestureControl.git
cd MacGestureControl
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
./build_app.sh --dmg      # builds dist/Gesture Control.app and dist/GestureControl.dmg
```
The first build also downloads the MediaPipe hand model (~8 MB) into `models/`.

Then drag **Gesture Control.app** into **Applications** (or open the DMG and drag it onto the
Applications shortcut), then open it.

**First launch:** the Settings window opens and walks you through two permissions:
- **Camera**: click *Allow Camera…* and accept the macOS prompt.
- **Accessibility**: click *Allow Accessibility…*, then switch on *Gesture Control* in
  System Settings → Privacy & Security → Accessibility. (It lets the app press Ctrl+→ and the volume keys.)

The first launch takes ~20 s while a font cache is built; after that it opens in about a second.

## Using it
- **Menu bar icon** (✋): turn gestures on/off, resume after a ✌️ pause, open the Camera Preview or
  Settings, quit. The icon shows the state: filled = active, outline = paused, slashed = off,
  ⚠︎ = needs attention.
- **Turning off** from the menu stops the camera completely. **Pausing with ✌️** keeps the camera on,
  watching for ✌️ to resume.
- **Settings**: switch each gesture on or off, swipe direction and sensitivity, camera, floating
  status badge, Open at Login, and permission status.
- **Camera Preview**: see what the camera sees and which pose is recognised. Handy for practising.

## Notes for development
- Run from source without building: `.venv/bin/python gesture_app.py`. If you haven't built the app yet, get the
  hand model first: `.venv/bin/python -c "from app import ensure_model; ensure_model()"`.
- The build is signed "ad hoc" (for this Mac). macOS ties permissions to the signature, so
  **after each rebuild**, remove Gesture Control from Accessibility in System Settings and add it
  again. To give the app to other people, sign it with an Apple Developer ID and notarize it.
- Settings are saved in `~/Library/Application Support/Gesture Control/settings.json`.

| File | What it does |
|---|---|
| `gesture_app.py` | Menu bar app: menu, windows, permissions flow |
| `settings_window.py`, `preview_window.py`, `ui_kit.py` | The Settings and Camera Preview windows (AppKit) |
| `engine.py` | Camera → hand tracking → gestures → actions, on a background thread |
| `gestures.py` | Gesture recognition rules |
| `settings.py` | Saved settings |
| `macos.py`, `permissions.py`, `indicator.py` | Key presses, permissions, floating badge |
| `GestureControl.spec`, `build_app.sh`, `tools/make_icon.py` | Packaging and the app icon |
| `app.py` | The original command-line version (still works) |

---

# Gestures

| Gesture | Action | Same as |
|---|---|---|
| Point with index finger, flick **left** | Desktop on the right | 3-finger swipe left / `Ctrl+→` |
| Point with index finger, flick **right** | Desktop on the left | 3-finger swipe right / `Ctrl+←` |
| Pinch all 5 fingertips together | Mission Control (pinch again to close) | 3-finger swipe up / `Ctrl+↑` |
| Thumbs up, held | Volume up (repeats every 0.3 s while held) | Volume-up key |
| Thumbs down, held | Volume down | Volume-down key |
| Open palm held still 1 s | Play / pause | Play/pause key |
| Peace sign ✌️ held 1 s | Pause / resume gestures (only ✌️ works while paused) | |

A fist does nothing, so you can rest your hand or pass through a fist between gestures.

**Floating indicator:** a badge at the top of the screen, on every desktop, shows whether
gestures are on or off, a progress bar while you hold a pose, and the last action.

Use `--invert` if you'd rather "hand right = go right".

## How it works
1. OpenCV reads webcam frames and mirrors them.
2. MediaPipe Hand Landmarker finds 21 points on your hand.
3. `gestures.py` turns points into gestures:
   - **Pose**: each frame the hand is named: point, peace, open, fist, thumbs up/down or other,
     from which fingers are straight (tip farther from the wrist than its middle joint), the thumb's
     direction, and how far the fingertips reach in 3D.
   - **Held poses**: the same pose held with the palm still (moving > 0.3 × hand size restarts the
     timer) fires once; thumbs keep repeating.
   - **Swipe** = pointing pose; the index fingertip moves ≥8% of frame width within 0.35 s, mostly horizontally.
   - **Pinch** = average 3D fingertip distance from their centre drops below 0.30 × hand size and is held 0.25 s. It re-arms whenever the fingertips are apart again (> 0.42), from any pose. Glitches shorter than 0.15 s don't restart the hold.
   - **Pinch** must not be a fist: the 3D "finger reach" (fingertip-to-knuckle distance) must stay above 0.55 × hand size, and the hand must stay still.
   - A 0.9 s cooldown after each gesture stops the "hand coming back" from firing the opposite swipe.
4. `macos.py` sends the result to macOS: `Ctrl+arrow` via System Events, media keys via Quartz.
   `indicator.py` draws the floating badge with AppKit.

## Setup
Clone the repo and create `.venv` as in [Install the app](#install-the-app); you don't need to run `build_app.sh`.
The first run downloads the MediaPipe hand model (~8 MB) into `models/`.

## Permissions (one-time, for the terminal app you run it from)
- **Camera**: System Settings → Privacy & Security → Camera
- **Accessibility**: System Settings → Privacy & Security → Accessibility (needed to press keys and change volume)
- **Keyboard shortcuts**: System Settings → Keyboard → Keyboard Shortcuts → Mission Control — make sure
  "Mission Control" and "Move left/right a space" are enabled (they are by default).
- You need at least 2 desktops (add one from Mission Control).

## Run
```bash
.venv/bin/python app.py --dry-run   # just print detected gestures
.venv/bin/python app.py             # control the Mac
.venv/bin/python app.py --no-preview   # no camera window; the floating badge shows status (Ctrl+C to quit)
.venv/bin/python test_gestures.py && .venv/bin/python test_app_logic.py   # offline logic tests
.venv/bin/python app.py --dry-run --log pinch.csv   # save per-frame measurements for tuning
```
Tuning knobs (thresholds, hold times, cooldown) are in `Config` in `gestures.py`.

---

# Air Writing

Write letters in the air with your index finger; they're recognized and typed as text.

```bash
.venv/bin/python air_write.py               # pen down = point with index finger
.venv/bin/python air_write.py --pen pinch   # pen down = thumb and index tips touching
.venv/bin/python test_air_write.py          # offline tests
```

| Action | How |
|---|---|
| Pen down | Point with your index finger (or pinch, with `--pen pinch`) |
| Pen up | Any other pose, or move your hand out of view |
| Finish a letter | Keep the pen up for 0.8 s |
| Space / delete / copy | `Space` / `Backspace` / `Enter` (copies the text to the clipboard) |
| Teach your handwriting | `Tab`, press a letter key, write it; repeat a few times per letter |
| Quit | `Esc` |

Tips: write big, one capital letter at a time, and stop for a moment at the end of each stroke
before lifting the pen.

## How it works
1. **Pen state** (`ink.py`): the pen-down pose must hold for 2 frames before it counts (one bad
   frame doesn't split a stroke). When the pen lifts, the last 0.08 s are trimmed, because the
   fingertip moves while the finger changes pose.
2. **Smoothing** (`ink.py`): a One Euro filter on the fingertip. It smooths heavily when the
   finger is slow (removes jitter) and lightly when it's fast (no lag).
3. **Letter end**: once the pen has been up for 0.8 s, the strokes are sent to the recognizer.
4. **Recognition** (`recognizer.py`): the $P point-cloud recognizer. It resamples the drawing to
   32 points, normalizes size and position, and finds the closest template. Stroke order and
   direction don't matter. Built-in templates for A–Z and 0–9 are in `letters.py`; letters you
   teach are saved to `templates/user_templates.json` and are usually much more accurate.

---

## License
[MIT](LICENSE): free to use, change and share, as long as the copyright notice stays with it.
