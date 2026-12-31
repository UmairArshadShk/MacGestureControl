"""4. Desk stretches and exercise counter.

Each exercise is a signal from the body points plus two thresholds: crossing the "into" threshold
starts a rep, coming back past the "out of" threshold completes it. The gap between the two keeps
noise from counting extra reps. A "stretch break" runs a short routine of desk-friendly moves.
"""

import math

from ..core import Event
from ..observation import (L_ANKLE, L_EAR, L_HIP, L_KNEE, L_SHOULDER, L_WRIST, R_ANKLE, R_EAR, R_HIP,
                           R_KNEE, R_SHOULDER, R_WRIST)
from . import Feature, Status


def _angle(a, b, c):
    """Angle at b (degrees) between b->a and b->c, 2D or 3D points."""
    v1 = [p - q for p, q in zip(a, b)]
    v2 = [p - q for p, q in zip(c, b)]
    n1, n2 = math.sqrt(sum(x * x for x in v1)), math.sqrt(sum(x * x for x in v2))
    if not n1 or not n2:
        return 180.0
    cos = sum(x * y for x, y in zip(v1, v2)) / (n1 * n2)
    return math.degrees(math.acos(max(-1.0, min(1.0, cos))))


def ear_tilt(b):
    """Head tilt in degrees from the line between the ears (0 = level)."""
    a, c = sorted((b.p(L_EAR), b.p(R_EAR)))
    return abs(math.degrees(math.atan2(c[1] - a[1], c[0] - a[0])))


def knee_angle(b):
    """Average knee bend (180 = straight legs), in 3D when available."""
    pts = b.world or b.points
    return (_angle(pts[L_HIP], pts[L_KNEE], pts[L_ANKLE]) + _angle(pts[R_HIP], pts[R_KNEE], pts[R_ANKLE])) / 2


# signal(obs) -> float or None;  "into" / "out" thresholds; "low" means the rep goes downwards
EXERCISES = {
    "arm_raises": {
        "label": "Arm raises", "tip": "Raise both arms above your head, then lower them.",
        "needs": (L_SHOULDER, R_SHOULDER, L_WRIST, R_WRIST),
        "signal": lambda b: ((b.p(L_SHOULDER)[1] - b.p(L_WRIST)[1]) + (b.p(R_SHOULDER)[1] - b.p(R_WRIST)[1]))
        / 2 / b.shoulder_width,
        "into": 0.6, "out": 0.0, "low": False,
    },
    "shoulder_shrugs": {
        "label": "Shoulder shrugs", "tip": "Lift your shoulders up to your ears, then drop them.",
        "needs": (L_SHOULDER, R_SHOULDER, L_EAR, R_EAR),
        "signal": lambda b: (b.shoulder_mid[1] - (b.p(L_EAR)[1] + b.p(R_EAR)[1]) / 2) / b.shoulder_width,
        "relative": True, "into": 0.80, "out": 0.93, "low": True,      # fraction of your resting value
    },
    "neck_tilts": {
        "label": "Neck tilts", "tip": "Tilt your head towards one shoulder, back to centre, then the other side.",
        "needs": (L_EAR, R_EAR),
        "signal": ear_tilt,
        "into": 15.0, "out": 6.0, "low": False,
    },
    "squats": {
        "label": "Squats", "tip": "Step back so your whole body is in view, then squat.",
        "needs": (L_HIP, R_HIP, L_KNEE, R_KNEE, L_ANKLE, R_ANKLE),
        "signal": knee_angle,
        "into": 110.0, "out": 160.0, "low": True,
    },
}

ROUTINES = {
    "stretch": [("neck_tilts", 6), ("shoulder_shrugs", 8), ("arm_raises", 8)],
}


class RepCounter:
    def __init__(self, spec, min_rep_s=0.5):
        self.spec, self.min_rep_s = spec, min_rep_s
        self.reps = 0
        self.in_rep = False
        self.last_rep_t = -1e9
        self.base = None
        self._base_samples = []

    def update(self, value, t):
        """Feed one reading. Returns True when a rep is completed."""
        s = self.spec
        if s.get("relative"):
            if self.base is None:
                self._base_samples.append(value)
                if len(self._base_samples) >= 8:
                    self.base = sorted(self._base_samples)[len(self._base_samples) // 2]
                return False
            value = value / (self.base or 1e-6)
        into = value <= s["into"] if s["low"] else value >= s["into"]
        out = value >= s["out"] if s["low"] else value <= s["out"]
        if not self.in_rep and into:
            self.in_rep = True
        elif self.in_rep and out:
            self.in_rep = False
            if t - self.last_rep_t >= self.min_rep_s:
                self.last_rep_t = t
                self.reps += 1
                return True
        return False


class Exercise(Feature):
    name, title = "exercise", "Exercise"

    def __init__(self, cfg, stats):
        super().__init__(cfg, stats)
        self.plan = []            # [(exercise, target reps)]
        self.counter = None
        self.visible = True

    @property
    def active(self):
        return bool(self.plan)

    def start(self, what="stretch", reps=10):
        """what: a routine name ('stretch') or an exercise name."""
        self.plan = list(ROUTINES[what]) if what in ROUTINES else [(what, reps)]
        self._next()
        first = EXERCISES[self.plan[0][0]]
        return Event(self.name, f"Let's go: {first['label']} ×{self.plan[0][1]}. {first['tip']}", "info")

    def stop(self):
        self.plan, self.counter = [], None

    def _next(self):
        self.counter = RepCounter(EXERCISES[self.plan[0][0]], self.cfg.get("min_rep_s", 0.5))

    def update(self, obs):
        if not self.plan:
            return []
        key, target = self.plan[0]
        spec = EXERCISES[key]
        b = obs.body
        self.visible = b is not None and b.seen(*spec["needs"])
        if not self.visible:
            return []
        if self.counter.update(spec["signal"](b), obs.t):
            self.stats.inc(f"exercise.{key}")
            if self.counter.reps >= target:
                self.plan.pop(0)
                if not self.plan:
                    self.counter = None
                    self.stats.inc("exercise.sessions")
                    return [Event(self.name, "Stretch break complete. Well done!", "info", ("notify",))]
                self._next()
                nxt = EXERCISES[self.plan[0][0]]
                return [Event(self.name, f"Next: {nxt['label']} ×{self.plan[0][1]}. {nxt['tip']}", "info")]
        return []

    def status(self):
        done = sum(v for k, v in self.stats.data.items() if k.startswith("exercise.") and k != "exercise.sessions")
        today = f"Today: {done} reps · {self.stats.get('exercise.sessions')} stretch breaks"
        if not self.plan:
            return Status("Press X for a stretch break", "idle", [today])
        key, target = self.plan[0]
        spec = EXERCISES[key]
        reps = self.counter.reps if self.counter else 0
        if spec.get("relative") and self.counter and self.counter.base is None:
            return Status(f"{spec['label']}: hold still a moment…", "warn", [spec["tip"]])
        if not self.visible:
            return Status(f"{spec['label']}: move so your body is in view", "warn", [spec["tip"]])
        return Status(f"{spec['label']}: {reps} / {target}", "ok", [spec["tip"], today])
