"""Settings: defaults below, overridden by ~/.deskmate/config.json (only the keys you change)."""

import copy
import json
from pathlib import Path

HOME = Path.home() / ".deskmate"
CONFIG_FILE = HOME / "config.json"

DEFAULTS = {
    "camera": {"index": 0, "fps": 10},
    "notifications": True,              # system notifications for nudges and alerts
    "features": {
        "posture": True, "breaks": True, "face_touch": True, "exercise": True,
        "auto_lock": True, "privacy": True, "focus": True, "meeting": True,
    },
    "posture": {
        "calibrate_s": 5,               # auto-calibrate "good posture" from the first seconds you're seen
        "head_drop": 0.15,              # head 15% lower (relative to shoulders) than calibrated = slouching
        "too_close": 1.25,              # face 25% bigger than calibrated = too close to the screen
        "tilt_deg": 10,                 # shoulders tilted more than this = leaning
        "nudge_after_s": 20,            # bad posture this long before a nudge
        "cooldown_s": 300,              # at most one posture nudge per 5 minutes
    },
    "breaks": {
        "stand_after_min": 50,          # remind to stand up after sitting this long
        "stand_repeat_min": 10,
        "away_counts_as_break_s": 120,  # leaving this long resets the sitting timer
        "eye_every_min": 20,            # 20-20-20 rule: every 20 min ...
        "eye_break_s": 20,              # ... look away for 20 s
        "low_blink_per_min": 8,         # fewer blinks than this (for 2 minutes) = staring
        "blink_cooldown_s": 600,
    },
    "face_touch": {"hold_s": 0.4, "alert": True},
    "exercise": {"min_rep_s": 0.5},
    "auto_lock": {"after_s": 60},
    "privacy": {"hold_s": 1.5, "cooldown_s": 60, "action": "notify"},   # or "sleep_display"
    "focus": {"glance_s": 5, "turn": 0.35, "look_down": 0.12},
    "meeting": {
        "hold_s": 1.0,
        "only_in_meeting_apps": True,
        # App name (as the OS reports it) -> shortcuts. "mod" = Cmd on macOS, Ctrl elsewhere.
        "apps": {
            "zoom.us": {"mute": "mod+shift+a", "raise_hand": "alt+y"},
            "Zoom": {"mute": "alt+a", "raise_hand": "alt+y"},
            "Microsoft Teams": {"mute": "mod+shift+m", "raise_hand": "mod+shift+k"},
            "Google Meet": {"mute": "mod+d", "raise_hand": "mod+ctrl+h"},
        },
        # Browsers are treated as Google Meet when only_in_meeting_apps is off
        "browser_app": "Google Meet",
        "browsers": ["Google Chrome", "Safari", "Arc", "Firefox", "Microsoft Edge", "Brave Browser"],
    },
}


def _merge(base, override):
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value
    return base


def load(path=CONFIG_FILE):
    cfg = copy.deepcopy(DEFAULTS)
    path = Path(path)
    if path.exists():
        try:
            _merge(cfg, json.loads(path.read_text()))
        except ValueError as exc:
            raise SystemExit(f"{path} is not valid JSON: {exc}")
    return cfg


def write_defaults(path=CONFIG_FILE):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(json.dumps(DEFAULTS, indent=2))
    return path
