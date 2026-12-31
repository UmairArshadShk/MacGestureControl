"""The features. Each one: update(observation) -> [Event], and status() -> Status for the dashboard."""

from dataclasses import dataclass, field


@dataclass
class Status:
    headline: str                    # short state, e.g. "Good" or "Slouching"
    level: str = "ok"                # ok | warn | bad | idle
    details: list = field(default_factory=list)   # extra lines


class Feature:
    name = ""
    title = ""

    def __init__(self, cfg, stats):
        self.cfg = cfg.get(self.name, {})
        self.full_cfg = cfg
        self.stats = stats
        self.last_t = None

    def tick(self, t):
        """Seconds since the previous frame (capped, so a stall doesn't count as a long time)."""
        dt = 0.0 if self.last_t is None else min(max(t - self.last_t, 0.0), 1.0)
        self.last_t = t
        return dt

    def update(self, obs):
        return []

    def status(self):
        return Status("—", "idle")


def all_features():
    from .auto_lock import AutoLock
    from .breaks import Breaks
    from .exercise import Exercise
    from .face_touch import FaceTouch
    from .focus import Focus
    from .meeting import Meeting
    from .posture import Posture
    from .privacy import Privacy
    return [Posture, Breaks, Focus, FaceTouch, Exercise, AutoLock, Privacy, Meeting]
