"""7. Focus tracker: time spent looking at the screen vs. looking away or down (e.g. at a phone).

Quick glances (shorter than `glance_s`) don't count as distractions. Time away from the desk is
not counted as distracted; that's a break.
"""

from ..core import fmt_duration
from . import Feature, Status


class Focus(Feature):
    name, title = "focus", "Focus"

    def __init__(self, cfg, stats):
        super().__init__(cfg, stats)
        self.pitch_base = None
        self.pitch_samples = []
        self.raw = "away"
        self.focused = False
        self.off_since = None
        self.streak_start = None

    def _classify(self, face):
        if face is None:
            return "away"
        if abs(face.yaw) > self.cfg["turn"]:
            return "turned"
        # learn your normal "looking at the screen" head pitch (slowly, while facing the screen)
        if abs(face.yaw) < 0.2:
            if self.pitch_base is None:
                self.pitch_samples.append(face.pitch)
                if len(self.pitch_samples) >= 30:
                    self.pitch_base = sorted(self.pitch_samples)[len(self.pitch_samples) // 2]
            elif face.pitch - self.pitch_base < self.cfg["look_down"]:
                self.pitch_base += 0.01 * (face.pitch - self.pitch_base)
        if self.pitch_base is not None and face.pitch - self.pitch_base > self.cfg["look_down"]:
            return "down"
        return "screen"

    def update(self, obs):
        dt = self.tick(obs.t)
        t = obs.t
        self.raw = self._classify(obs.face) if obs.present else "away"
        if self.raw == "screen":
            self.off_since = None
            if not self.focused:
                self.focused, self.streak_start = True, t
        else:
            self.off_since = self.off_since if self.off_since is not None else t
            if self.focused and t - self.off_since >= self.cfg["glance_s"]:
                self.focused = False
                self.stats.max("focus.longest_streak_s", self.off_since - self.streak_start)
                if self.raw != "away":
                    self.stats.inc("focus.distractions")
        if self.focused:
            self.stats.add("focus.focused_s", dt)
            self.stats.max("focus.longest_streak_s", t - self.streak_start)
        elif self.raw in ("turned", "down"):
            self.stats.add("focus.distracted_s", dt)
        return []

    def status(self):
        today = (f"Today: {fmt_duration(self.stats.get('focus.focused_s'))} focused · "
                 f"{self.stats.get('focus.distractions')} distractions")
        if self.focused:
            return Status(f"Focused · {fmt_duration(self.last_t - self.streak_start)} streak", "ok", [today])
        label = {"away": "Away from desk", "turned": "Looking away", "down": "Looking down (phone?)",
                 "screen": "Back on screen"}[self.raw]
        return Status(label, "idle" if self.raw == "away" else "warn", [today])
