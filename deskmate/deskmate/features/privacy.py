"""6. Shoulder-surfer alert: warns when someone else is looking at your screen.

You are the largest (closest) face. Any other face that is turned towards the screen for
`hold_s` seconds triggers an alert (and optionally puts the display to sleep).
"""

from ..core import Event, Hold
from . import Feature, Status


class Privacy(Feature):
    name, title = "privacy", "Privacy"

    def __init__(self, cfg, stats):
        super().__init__(cfg, stats)
        self.hold = Hold(self.cfg["hold_s"], grace=0.5)
        self.last_alert = -1e9
        self.watchers = 0

    def update(self, obs):
        self.watchers = sum(1 for f in obs.faces[1:] if abs(f.yaw) < 0.4)
        if self.hold.update(self.watchers > 0, obs.t) and obs.t - self.last_alert >= self.cfg["cooldown_s"]:
            self.last_alert = obs.t
            self.stats.inc("privacy.alerts")
            action = ("sleep_display",) if self.cfg.get("action") == "sleep_display" else ("notify",)
            who = "Someone else is" if self.watchers == 1 else f"{self.watchers} other people are"
            return [Event(self.name, f"{who} looking at your screen.", "alert", action)]
        return []

    def status(self):
        line = f"Alerts today: {self.stats.get('privacy.alerts')}"
        if self.watchers:
            return Status(f"{self.watchers} other face{'s' if self.watchers > 1 else ''} watching", "bad", [line])
        return Status("Only you", "ok", [line])
