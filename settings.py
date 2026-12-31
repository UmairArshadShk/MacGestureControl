"""User settings for the Gesture Control app, saved as JSON in Application Support."""

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from gestures import ALL_GESTURES, Config

SETTINGS_DIR = Path.home() / "Library" / "Application Support" / "Gesture Control"
SETTINGS_FILE = SETTINGS_DIR / "settings.json"

# Swipe sensitivity slider (0..1) -> how far the fingertip must travel (fraction of frame width).
SWIPE_DX_LOW, SWIPE_DX_HIGH = 0.14, 0.05   # low sensitivity = long flick, high = short flick


@dataclass
class Settings:
    enabled: bool = True                                  # master on/off
    gestures: dict = field(default_factory=lambda: {g: True for g in ALL_GESTURES})
    camera_index: int = 0
    invert_swipe: bool = False                            # False = trackpad style
    swipe_sensitivity: float = 0.67                       # 0..1 (0.67 = the tuned 0.08 default)
    show_indicator: bool = True
    onboarded: bool = False                               # finished the first-launch walkthrough

    @property
    def swipe_min_dx(self):
        s = min(max(self.swipe_sensitivity, 0.0), 1.0)
        return SWIPE_DX_LOW + (SWIPE_DX_HIGH - SWIPE_DX_LOW) * s

    def active_gestures(self):
        return {g for g, on in self.gestures.items() if on and g in ALL_GESTURES}

    def apply_to(self, cfg: Config):
        cfg.gestures = self.active_gestures()
        cfg.swipe_min_dx = self.swipe_min_dx
        return cfg

    @classmethod
    def load(cls, path=SETTINGS_FILE):
        path = Path(path)
        s = cls()
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            return s                                      # first launch or unreadable: defaults
        known = {f.name for f in fields(cls)}
        for key, value in data.items():
            if key == "gestures" and isinstance(value, dict):
                s.gestures.update({g: bool(v) for g, v in value.items() if g in ALL_GESTURES})
            elif key in known:
                setattr(s, key, value)
        return s

    def save(self, path=SETTINGS_FILE):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2))
        tmp.replace(path)                                 # atomic: never a half-written file
