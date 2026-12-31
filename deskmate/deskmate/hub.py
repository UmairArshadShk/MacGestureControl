"""The hub: feeds each observation to the enabled features and carries out their actions."""

import time
from collections import deque

from .core import Event, Stats
from .features import all_features


class Hub:
    def __init__(self, cfg, platform, stats=None):
        self.cfg = cfg
        self.platform = platform
        self.stats = stats or Stats()
        self.features = {}
        for cls in all_features():
            if cfg["features"].get(cls.name, True):
                self.features[cls.name] = cls(cfg, self.stats)
        self.events = deque(maxlen=50)     # newest first, for the dashboard
        self.paused = False
        self.bell = False                  # the dashboard rings the terminal bell when set
        self._next_app_check = 0.0
        self._next_save = time.monotonic() + 30

    def get(self, name):
        return self.features.get(name)

    @property
    def needs_full_body_rate(self):
        ex = self.get("exercise")
        return bool(ex and ex.active)

    def update(self, obs):
        if self.paused:
            return []
        meeting = self.get("meeting")
        if meeting and obs.t >= self._next_app_check:
            self._next_app_check = obs.t + 1.0
            try:
                meeting.set_app(self.platform.frontmost_app())
            except Exception:
                meeting.set_app(None)
        events = []
        for feature in self.features.values():
            events += feature.update(obs)
        for event in events:
            self.handle(event)
        if time.monotonic() >= self._next_save:
            self._next_save = time.monotonic() + 30
            self.stats.save()
        return events

    def handle(self, event):
        self.events.appendleft(event)
        kind = event.action[0] if event.action else None
        try:
            if kind == "notify" and self.cfg.get("notifications", True):
                self.platform.notify("DeskMate", event.message)
            elif kind == "sound":
                self.bell = True
            elif kind == "lock":
                self.platform.lock_screen()
            elif kind == "sleep_display":
                self.platform.sleep_display()
            elif kind == "keys":
                self.platform.press(event.action[1])
        except Exception as exc:   # an OS action failing must never stop tracking
            self.events.appendleft(Event("deskmate", f"Couldn't {kind}: {exc}", "alert"))

    # --- Commands from the user ------------------------------------------------------------------

    def toggle_pause(self):
        self.paused = not self.paused
        self.events.appendleft(Event("deskmate", "Paused" if self.paused else "Resumed", "info"))

    def calibrate_posture(self):
        posture = self.get("posture")
        if posture:
            posture.calibrate()
            self.events.appendleft(Event("posture", "Re-learning your good posture: sit up straight for a few seconds.", "info"))

    def toggle_exercise(self, what="stretch"):
        ex = self.get("exercise")
        if not ex:
            return
        if ex.active:
            ex.stop()
            self.events.appendleft(Event("exercise", "Exercise stopped.", "info"))
        else:
            self.handle(ex.start(what))

    def close(self):
        self.stats.save()
