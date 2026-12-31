"""Gesture recognition from MediaPipe hand landmarks (pure logic, no camera).

Landmarks are 21 (x, y) points in normalized image coordinates (0..1),
taken from a horizontally *mirrored* frame so that "left" means the
user's left. Index reference:
    0 wrist | 1-4 thumb | 5-8 index | 9-12 middle | 13-16 ring | 17-20 pinky
    (MCP, PIP, DIP, TIP for each finger; thumb is CMC, MCP, IP, TIP)
"""

from collections import deque
from dataclasses import dataclass, field
import math

# Gestures that can be switched on/off individually (Settings).
ALL_GESTURES = ("swipe", "pinch", "volume", "play_pause", "toggle")


WRIST = 0
FINGER_TIPS = (8, 12, 16, 20)
FINGER_PIPS = (6, 10, 14, 18)
ALL_TIPS = (4, 8, 12, 16, 20)
PALM = (0, 5, 9, 13, 17)


def _dist(a, b):
    """Distance between two points; works for 2D image points and 3D world points."""
    return math.dist(a, b)


def hand_size(lm):
    """Wrist to middle-finger knuckle: a scale reference independent of distance to camera."""
    return _dist(lm[WRIST], lm[9]) or 1e-6


def palm_center(lm):
    xs = [lm[i][0] for i in PALM]
    ys = [lm[i][1] for i in PALM]
    return sum(xs) / len(xs), sum(ys) / len(ys)


def finger_states(lm):
    """(index, middle, ring, pinky): True if that finger is straight, i.e. its tip is clearly
    farther from the wrist than its middle joint."""
    w = lm[WRIST]
    return tuple(_dist(w, lm[t]) > 1.15 * _dist(w, lm[p]) for t, p in zip(FINGER_TIPS, FINGER_PIPS))


def extended_fingers(lm):
    """Count non-thumb fingers that are straight."""
    return sum(finger_states(lm))


def is_pointing(lm):
    """Index finger straight, middle/ring/pinky folded. The thumb is ignored."""
    index, middle, ring, pinky = finger_states(lm)
    return index and not (middle or ring or pinky)


FINGER_MCPS = (5, 9, 13, 17)


def finger_reach(pts):
    """How far the fingertips reach out from their own knuckles, relative to hand size.

    Pass MediaPipe's 3D *world* landmarks (x, y, z in metres) so the result doesn't depend on
    which way the hand points. In 2D, fingers pointing at the camera look short and a pinch
    gets mistaken for a fist.
      open hand ~0.9-1.0 | pinch ~0.7-0.9 (fingers bent mostly at the knuckle) | fist ~0.3-0.4
    """
    reach = sum(math.dist(pts[t], pts[m]) for t, m in zip(FINGER_TIPS, FINGER_MCPS)) / 4
    size = math.dist(pts[WRIST], pts[9]) or 1e-6
    return reach / size


def tip_spread(pts):
    """Average distance of the 5 fingertips from their centroid, relative to hand size.
    ~0.7+ for an open hand, ~0.2 when all fingertips are pinched together.
    Pass 3D world points so the value doesn't change with the hand's angle to the camera."""
    dims = len(pts[0])
    centre = tuple(sum(pts[i][d] for i in ALL_TIPS) / 5 for d in range(dims))
    return sum(_dist(pts[i], centre) for i in ALL_TIPS) / 5 / hand_size(pts)


@dataclass
class Config:
    swipe_window_s: float = 0.35     # how far back we look when measuring a swipe
    swipe_min_dx: float = 0.08       # index-fingertip travel needed, as a fraction of frame width
    swipe_max_slope: float = 0.8     # |dy| must be below this * |dx| (keeps swipes horizontal)
    pinch_spread: float = 0.30       # tip_spread below this = pinched
    pinch_release: float = 0.42      # tip_spread above this = fingers apart again (re-arms the pinch)
    pinch_hold_s: float = 0.25       # pinch must be held this long (a fist on the way to a swipe is brief)
    pinch_grace_s: float = 0.15      # a glitch shorter than this doesn't restart the hold
    pinch_min_reach: float = 0.55    # finger_reach below this = fist, not pinch
    pinch_max_move: float = 0.35     # palm may drift at most this * hand_size while pinching
    cooldown_s: float = 0.9          # ignore everything for this long after a gesture fires
    # Held poses (hand must stay still while holding)
    hold_max_move: float = 0.3       # palm may drift at most this * hand_size during a hold
    thumbs_hold_s: float = 0.4       # thumbs up/down: first volume step after this long ...
    thumbs_repeat_s: float = 0.3     # ... then another step every this long while held
    palm_hold_s: float = 1.0         # open palm held -> play/pause
    peace_hold_s: float = 1.0        # two fingers (peace sign) held -> gesture control on/off
    open_min_spread: float = 0.45    # open palm needs the fingertips this spread out
    thumb_min_raise: float = 0.45    # thumb tip this far (x hand size) above/below its knuckle
    gestures: set = field(default_factory=lambda: set(ALL_GESTURES))   # which gestures are active


def classify_pose(lm, spread, reach, cfg):
    """Name the hand shape: point, peace, open, fist, thumbs_up, thumbs_down or other."""
    index, middle, ring, pinky = finger_states(lm)
    if index and not (middle or ring or pinky):
        return "point"
    if index and middle and not (ring or pinky):
        return "peace"
    if index and middle and ring and pinky:
        # All fingers straight. Fingertips apart = open palm; bunched together = a pinch forming.
        return "open" if spread >= cfg.open_min_spread else "other"
    if not (index or middle or ring or pinky):
        # All four fingers folded: the thumb decides.
        raise_ = (lm[2][1] - lm[4][1]) / hand_size(lm)    # + when the thumb tip is above its knuckle
        pips_y = [lm[i][1] for i in FINGER_PIPS]
        if raise_ > cfg.thumb_min_raise and lm[4][1] < min(pips_y):
            return "thumbs_up"
        if -raise_ > cfg.thumb_min_raise and lm[4][1] > max(pips_y):
            return "thumbs_down"
        if reach < cfg.pinch_min_reach:    # truly curled in 3D (a pinch can look folded in 2D)
            return "fist"
    return "other"


HOLD_GESTURE = {"thumbs_up": "volume", "thumbs_down": "volume", "open": "play_pause", "peace": "toggle"}

HOLDS = {  # pose -> (seconds to hold, repeat interval or None)
    "thumbs_up": ("thumbs_hold_s", "thumbs_repeat_s"),
    "thumbs_down": ("thumbs_hold_s", "thumbs_repeat_s"),
    "open": ("palm_hold_s", None),
    "peace": ("peace_hold_s", None),
}


class GestureDetector:
    def __init__(self, config: Config | None = None):
        self.cfg = config or Config()
        self.enabled = True           # peace-sign hold turns everything off/on
        self.pose = None
        self.hold_pose = None         # pose currently being held
        self.hold_start = 0.0
        self.hold_anchor = None       # palm position when the hold started
        self.hold_fired = None        # when the hold last fired (None = not yet)
        self.hold_progress = None     # (pose, 0..1) for the indicator
        self.track = deque()          # (t, x, y) of the index fingertip while pointing
        self.cooldown_until = 0.0
        self.pinch_armed = True       # pinch only fires after the fingertips were apart
        self.pinch_start = None       # (t, x, y) when the current pinch began
        self.last_together = 0.0      # last time the fingertips were together (for the grace period)
        self.state = "no hand"        # human-readable status for the HUD
        self.debug = ""               # live measurements, handy for tuning thresholds
        self.metrics = {}             # same numbers as a dict, for logging

    def reset(self):
        self.track.clear()
        self.pinch_start = None

    def update(self, lm, t, world=None):
        """Feed one frame. `lm` is a list of 21 (x, y) image points or None if no hand; `world` is
        the matching 21 (x, y, z) 3D points (falls back to `lm`). Returns an event or None:
          'swipe_left', 'swipe_right', 'pinch', 'volume_up', 'volume_down', 'play_pause',
          'enabled', 'disabled'."""
        cfg = self.cfg
        if lm is None:
            self.reset()
            self._reset_hold()
            self.metrics = {}
            self.pose = None
            self.state = "no hand"
            return None

        spread = tip_spread(world or lm)
        fingers = extended_fingers(lm)
        reach = finger_reach(world or lm)
        pose = classify_pose(lm, spread, reach, cfg)
        self.pose = pose
        self.metrics = {"spread": spread, "reach": reach, "up": fingers, "pose": pose}
        if spread > cfg.pinch_release:
            self.pinch_armed = True       # fingertips apart (any pose): the next pinch may fire
        self.debug = f"{pose}  spread {spread:.2f}  up {fingers}  reach {reach:.2f}"

        # Held poses. While off, only the peace sign (to turn back on) counts.
        active = cfg.gestures
        holdable = {p for p, g in HOLD_GESTURE.items() if g in active}
        if not self.enabled:
            holdable &= {"peace"}         # while off, only the on/off gesture counts
        event = self._hold(pose if pose in holdable else None, lm, t)
        if event:
            return event

        if not self.enabled:
            self.state = "off (hold a peace sign to turn on)"
            return None

        if t < self.cooldown_until:
            self.reset()
            self.state = "cooldown"
            return None

        # --- Swipe: point with the index finger and flick it left or right --
        # Checked first: a pointing hand is never a pinch or a fist.
        if is_pointing(lm):
            if "swipe" not in cfg.gestures:
                self.state = "pointing (swipes turned off)"
                return None
            return self._swipe(lm[8], t)
        self.track.clear()

        # --- Pinch: all five fingertips brought together -------------------
        if "pinch" not in cfg.gestures:
            self.pinch_start = None
            self.state = f"hand ({fingers} fingers up)"
            return None
        return self._pinch(lm, t, spread, reach, fingers)

    def _pinch(self, lm, t, spread, reach, fingers):
        cfg = self.cfg
        px, py = palm_center(lm)
        together = spread < cfg.pinch_spread

        if together and reach < cfg.pinch_min_reach:
            # Fist: fingers folded into the palm. Never a pinch.
            self.pinch_start = None
            self.state = f"fist (reach {reach:.2f} < {cfg.pinch_min_reach})"
            return None

        if together and not self.pinch_armed:
            self.state = "pinch: open fingers, then pinch again"
            return None

        if together:
            self.last_together = t
            if self.pinch_start is None:
                self.pinch_start = (t, px, py)
            t0, x0, y0 = self.pinch_start
            if math.hypot(px - x0, py - y0) > cfg.pinch_max_move * hand_size(lm):
                # Hand is travelling: restart the hold timer from here.
                self.pinch_start = (t, px, py)
                self.state = "pinch: hold your hand still"
                return None
            held = t - t0
            self.state = f"pinching {held:.2f}/{cfg.pinch_hold_s}s"
            if held >= cfg.pinch_hold_s:
                return self._fire("pinch", t)
            return None

        if self.pinch_start is not None and t - self.last_together <= cfg.pinch_grace_s:
            # One or two noisy frames in the middle of a pinch: keep the hold timer running.
            self.state = "pinching (glitch ignored)"
            return None
        self.pinch_start = None

        if spread < cfg.pinch_release:
            self.state = f"almost pinch: tips {spread:.2f}, need < {cfg.pinch_spread}"
        else:
            self.state = f"hand ({fingers} fingers up)"
        return None

    def _swipe(self, tip, t):
        """One finger up: a fast, mostly horizontal flick of the fingertip is a swipe."""
        cfg = self.cfg
        self.pinch_start = None
        x, y = tip
        self.track.append((t, x, y))
        while self.track and t - self.track[0][0] > cfg.swipe_window_s:
            self.track.popleft()
        self.state = "pointing"

        t0, x0, y0 = self.track[0]
        dx, dy = x - x0, y - y0
        if abs(dx) >= cfg.swipe_min_dx and abs(dy) <= cfg.swipe_max_slope * abs(dx):
            return self._fire("swipe_right" if dx > 0 else "swipe_left", t)
        return None

    def _reset_hold(self):
        self.hold_pose = self.hold_fired = None
        self.hold_progress = None

    def _hold(self, pose, lm, t):
        """Fire when `pose` has been held still long enough (repeating for volume)."""
        cfg = self.cfg
        if pose is None:
            self._reset_hold()
            return None
        palm = palm_center(lm)
        if pose != self.hold_pose or math.dist(palm, self.hold_anchor) > cfg.hold_max_move * hand_size(lm):
            self.hold_pose, self.hold_start, self.hold_anchor, self.hold_fired = pose, t, palm, None
        hold_attr, repeat_attr = HOLDS[pose]
        need = getattr(cfg, hold_attr)
        if self.hold_fired is None:
            self.hold_progress = (pose, min((t - self.hold_start) / need, 1.0))
            if t - self.hold_start >= need:
                self.hold_fired = t
                return self._hold_event(pose, t)
        elif repeat_attr and t - self.hold_fired >= getattr(cfg, repeat_attr):
            self.hold_fired = t
            return self._hold_event(pose, t)
        return None

    def _hold_event(self, pose, t):
        if pose == "peace":
            self.enabled = not self.enabled
            event = "enabled" if self.enabled else "disabled"
        else:
            event = {"open": "play_pause", "thumbs_up": "volume_up", "thumbs_down": "volume_down"}[pose]
            self.state = event
            return event
        # On/off: pause swipes/pinches briefly so the hand settling doesn't trigger one.
        self.cooldown_until = t + self.cfg.cooldown_s
        self.reset()
        self.state = event
        return event

    def _fire(self, event, t):
        self.cooldown_until = t + self.cfg.cooldown_s
        if event == "pinch":
            self.pinch_armed = False      # holding the pinch must not fire it again
        self.reset()
        self.state = event
        return event
