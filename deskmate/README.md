# DeskMate

A desk wellness companion that uses your webcam. It runs in the terminal, on macOS, Linux and
Windows. Everything is processed on your computer; no video is stored or sent anywhere.

| | Feature | What it does |
|---|---|---|
| 🧍 | **Posture coach** | Nudges you after 20 s of slouching, leaning, or sitting too close to the screen |
| ☕ | **Breaks & eyes** | Stand-up reminder after 50 min sitting · 20-20-20 eye breaks (clears itself when you look away) · low blink-rate nudge |
| 🎯 | **Focus tracker** | Focused time vs. looking away or down at your phone; short glances don't count |
| ✋ | **Face-touch tracker** | Counts hand-to-face and hand-to-mouth (nail biting) touches, with a soft beep |
| 💪 | **Exercise** | Guided 2-minute stretch break (neck tilts, shoulder shrugs, arm raises) with rep counting; squats too |
| 🔒 | **Auto-lock** | Locks the computer after 60 s with nobody in front of it (never because the camera failed) |
| 👀 | **Privacy** | Alerts you when someone else is looking at your screen |
| 🎥 | **Meeting gestures** | In Zoom / Teams / Meet: raised open hand ✋ = mute/unmute, 👍 = raise hand |

## Run it
From this folder, using the project's virtual environment:

```bash
../.venv/bin/python -m deskmate --dry-run     # try it safely: actions are only logged
../.venv/bin/python -m deskmate               # the real thing
../.venv/bin/python -m deskmate stats         # last 7 days
```

On a fresh machine: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`.
The first run downloads three small models (~17 MB) into `~/.deskmate/models`.

**Keys in the dashboard:** `C` re-learn your good posture · `X` start/stop a stretch break ·
`V` show/hide the camera preview · `P` pause everything · `Q` quit.

**Options:**
```bash
--only posture,breaks,focus     # run just some features
--exercise squats               # start straight into an exercise (stretch, arm_raises, shoulder_shrugs, neck_tilts, squats)
--preview                       # camera preview with tracking and posture coaching (or press V)
--camera 1                      # use another camera
```

**Camera preview** (`--preview` or `V`) shows what DeskMate sees and how you're doing:
- Your skeleton turns **green** for good posture, **red** when something's off.
- A green dotted line marks **your best head height**; when you slouch, an arrow shows how far to lift.
- Meters compare you to your calibrated posture: head height (% of your best), shoulder tilt, distance.
- Your face box shows focus (green = on screen) and turns red when you touch your face; other
  faces watching your screen are marked in red. A side panel lists every feature's status.

**Tips**
- Sit up straight for the first 5 seconds: that's when DeskMate learns your good posture
  (press `C` to redo it, e.g. after moving your chair).
- The camera should see your head and shoulders.

## Permissions
- **Camera** for the terminal app you run it from.
- **macOS:** Accessibility for that terminal (meeting shortcuts and the lock shortcut press keys).
- **Linux:** `notify-send`, `loginctl`, `xset` and `xdotool` are used when installed (X11).
- **Windows:** uses built-in Windows APIs; no extra installs.

## Settings
`python -m deskmate config` creates `~/.deskmate/config.json` with every setting and its default.
Edit it to change thresholds (e.g. `"auto_lock": {"after_s": 120}`), switch features off
(`"features": {"face_touch": false}`), turn off notifications, or add meeting app shortcuts.
Daily stats are saved in `~/.deskmate/stats/`.

## How it works
```
camera ──► vision.py ──► Observation ──► hub.py ──► 8 features ──► Events ──► platforms/*
           (face, hands,   (simple signals:          (each: update()      (notify, lock,
            body models)    head turn, blink,          + status())          keys, sleep display)
                            face box, hand pose,                    │
                            body points)                            └──► tui.py dashboard + daily stats
```
- `vision.py` runs MediaPipe's face, hand and body models and turns their output into an
  `Observation` (`observation.py`). The body model runs every 3rd frame, every frame during exercise.
- `features/` holds one small file per feature. Features only see `Observation`s, so they're
  tested with synthetic data (`tests/`, run with `../.venv/bin/python -m pytest`).
- `platforms/` holds the OS-specific actions behind one interface (`macos.py`, `linux.py`,
  `windows.py`). This is what makes the planned desktop apps possible without touching the features.

## Limits worth knowing
- The camera sees in 2D: a hand held in front of your face counts as touching it.
- A face on a poster or a video call on another screen could trigger the privacy alert.
- Meeting shortcuts are each app's defaults; change them in the config if you've customised them.
