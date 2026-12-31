"""5. Auto-lock: lock the computer when you've walked away.

Nobody seen (no face and no body) for `after_s` seconds -> lock once. It never locks because the
camera failed: only when the camera is working and sees an empty chair.
"""

from ..core import Event, fmt_duration
from . import Feature, Status


class AutoLock(Feature):
    name, title = "auto_lock", "Auto-lock"

    def __init__(self, cfg, stats):
        super().__init__(cfg, stats)
        self.absent_since = None
        self.locked = False
        self.camera_ok = True
        self.now = 0.0

    def update(self, obs):
        self.now = obs.t
        self.camera_ok = obs.camera_ok
        if not obs.camera_ok or obs.present:
            self.absent_since = None
            self.locked = False
            return []
        if self.absent_since is None:
            self.absent_since = obs.t
        if not self.locked and obs.t - self.absent_since >= self.cfg["after_s"]:
            self.locked = True
            self.stats.inc("auto_lock.locks")
            return [Event(self.name, "You stepped away, so the screen was locked.", "alert", ("lock",))]
        return []

    def status(self):
        if not self.camera_ok:
            return Status("Camera unavailable (won't lock)", "warn")
        if self.locked:
            return Status("Locked while you were away", "idle", [f"Locks today: {self.stats.get('auto_lock.locks')}"])
        if self.absent_since is None:
            return Status("You're here", "ok", [f"Locks after {fmt_duration(self.cfg['after_s'])} away"])
        left = self.cfg["after_s"] - (self.now - self.absent_since)
        return Status(f"Nobody seen · locking in {fmt_duration(max(left, 0))}", "warn")
