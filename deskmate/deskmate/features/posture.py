"""1. Posture coach: slouching, leaning, or sitting too close to the screen.

"Good posture" is learned from the first few seconds you're seen (or when you press C), then
compared against: head height above the shoulders (drops when you slouch or crane forward),
the shoulder line angle (leaning), and face size (bigger = closer to the screen).
"""

import math
import statistics

from ..core import Event, Hold
from ..observation import L_SHOULDER, NOSE, R_SHOULDER
from . import Feature, Status


def measure(obs):
    """(head_height, shoulder_tilt_deg, face_width) or None if the body isn't visible."""
    b = obs.body
    if b is None or not b.seen(NOSE, L_SHOULDER, R_SHOULDER):
        return None
    mid = b.shoulder_mid
    head = (mid[1] - b.p(NOSE)[1]) / b.shoulder_width
    a, c = sorted((b.p(L_SHOULDER), b.p(R_SHOULDER)))
    tilt = math.degrees(math.atan2(c[1] - a[1], c[0] - a[0]))
    face_w = obs.face.width if obs.face else None
    return head, tilt, face_w


class Posture(Feature):
    name, title = "posture", "Posture"

    def __init__(self, cfg, stats):
        super().__init__(cfg, stats)
        self.hold = Hold(self.cfg["nudge_after_s"], grace=2.0)
        self.last_nudge = -1e9
        self.calibrate()

    def calibrate(self):
        self.baseline = None
        self.samples = []
        self.calib_start = None
        self.problems = []
        self.visible = False
        self.current = None          # latest (head, tilt, face_w), for the preview overlay

    def calibration_progress(self, t):
        """0..1 while learning your good posture."""
        if self.baseline is not None:
            return 1.0
        if self.calib_start is None:
            return 0.0
        return min((t - self.calib_start) / self.cfg["calibrate_s"], 1.0)

    def readings(self):
        """How you compare to your calibrated good posture, for coaching in the preview.
        head: % of your best head height · tilt: degrees off level · closer: % nearer than usual."""
        if self.baseline is None or self.current is None:
            return None
        head, tilt, face_w = self.current
        base_head, base_tilt, base_face = self.baseline
        return {
            "head_pct": 100 * head / (base_head or 1e-6),
            "head_limit_pct": 100 * (1 - self.cfg["head_drop"]),
            "tilt_off": tilt - base_tilt,
            "tilt_limit": self.cfg["tilt_deg"],
            "closer_pct": (100 * (face_w / base_face - 1)) if face_w and base_face else None,
            "closer_limit_pct": 100 * (self.cfg["too_close"] - 1),
            "base_head": base_head,
            "base_tilt": base_tilt,
        }

    def update(self, obs):
        dt = self.tick(obs.t)
        m = measure(obs)
        self.visible = m is not None
        self.current = m
        if m is None:
            self.hold.update(False, obs.t)
            return []

        if self.baseline is None:
            self.calib_start = self.calib_start if self.calib_start is not None else obs.t
            self.samples.append(m)
            if obs.t - self.calib_start >= self.cfg["calibrate_s"] and len(self.samples) >= 5:
                faces = [s[2] for s in self.samples if s[2]]
                self.baseline = (statistics.median(s[0] for s in self.samples),
                                 statistics.median(s[1] for s in self.samples),
                                 statistics.median(faces) if faces else None)
            return []

        head, tilt, face_w = m
        base_head, base_tilt, base_face = self.baseline
        problems = []
        if head < base_head * (1 - self.cfg["head_drop"]):
            problems.append("Slouching")
        if face_w and base_face and face_w > base_face * self.cfg["too_close"]:
            problems.append("Too close to the screen")
        if abs(tilt - base_tilt) > self.cfg["tilt_deg"]:
            problems.append("Leaning to one side")
        self.problems = problems
        self.stats.add("posture.bad_s" if problems else "posture.good_s", dt)

        if self.hold.update(bool(problems), obs.t) and obs.t - self.last_nudge >= self.cfg["cooldown_s"]:
            self.last_nudge = obs.t
            self.stats.inc("posture.nudges")
            return [Event(self.name, f"{', '.join(problems)}. Sit up tall and relax your shoulders.",
                          "nudge", ("notify",))]
        return []

    def status(self):
        good, bad = self.stats.get("posture.good_s"), self.stats.get("posture.bad_s")
        today = f"Good {round(100 * good / (good + bad))}% of today" if good + bad > 60 else "Collecting today's data"
        if self.baseline is None:
            return Status("Calibrating — sit up straight", "idle", ["Learning your good posture…"])
        if not self.visible:
            return Status("Shoulders not visible", "idle", [today])
        if self.problems:
            return Status(" · ".join(self.problems), "bad", [today])
        return Status("Good", "ok", [today])
