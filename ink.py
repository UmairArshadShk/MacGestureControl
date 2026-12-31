"""Turning a moving fingertip into pen strokes (pure logic, no camera).

  InkTracker    - decides pen down / pen up, collects strokes, and says when a letter is done
                  (the pen has been up for a short pause).
"""

from dataclasses import dataclass
import math

from filters import OneEuroFilter, PointFilter  # noqa: F401  (re-exported for air_write.py)


@dataclass
class InkConfig:
    letter_pause_s: float = 0.8      # pen up this long = letter finished, send to the recognizer
    debounce_frames: int = 2         # pen state must hold this many frames before it switches
    trim_s: float = 0.08             # drop this much from the end of a stroke (finger changing pose)
    min_point_gap_px: float = 2.0    # skip points closer than this to the previous one
    min_stroke_len_px: float = 15.0  # shorter strokes are accidental blips, not ink


def path_length(points):
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


class InkTracker:
    def __init__(self, config: InkConfig | None = None):
        self.cfg = config or InkConfig()
        self.strokes = []          # finished strokes of the current letter: lists of (x, y)
        self.current = None        # stroke being drawn: list of (t, x, y), or None when pen is up
        self.pen = False           # debounced pen state
        self._pending = 0          # frames the raw pen state has disagreed with self.pen
        self._raw_change_t = 0.0   # when the raw state first started to disagree
        self._pending_pts = []     # points seen while waiting to confirm pen-down
        self.pen_up_t = 0.0

    def clear(self):
        self.strokes = []
        self.current = None

    @property
    def ink(self):
        """Everything to draw on screen: finished strokes plus the one in progress."""
        live = [[(x, y) for _, x, y in self.current]] if self.current else []
        return self.strokes + live

    def update(self, pen_raw, pt, t):
        """Feed one frame. `pen_raw`: is the pen-down pose detected this frame. `pt`: the (smoothed)
        pen position in pixels, or None if there is no hand. Returns the finished letter's strokes
        once the pen has been up for `letter_pause_s`, otherwise None."""
        cfg = self.cfg
        if pt is None:
            pen_raw = False

        # Debounce: one misdetected frame shouldn't split a stroke in two.
        if pen_raw != self.pen:
            if self._pending == 0:
                self._raw_change_t = t
                self._pending_pts = []
            self._pending += 1
            if pen_raw and pt is not None:
                self._pending_pts.append((t, pt[0], pt[1]))
            if self._pending >= cfg.debounce_frames:
                self.pen = pen_raw
                self._pending = 0
                if self.pen:
                    # Start from where the pen really went down, not where we confirmed it.
                    self.current = self._pending_pts[:-1]
                else:
                    self._end_stroke(t)
        else:
            self._pending = 0

        if self.pen and pt is not None:
            if not self.current or math.dist(self.current[-1][1:], pt) >= cfg.min_point_gap_px:
                self.current.append((t, pt[0], pt[1]))

        if (not self.pen and self.current is None and self.strokes
                and t - self.pen_up_t >= cfg.letter_pause_s):
            letter, self.strokes = self.strokes, []
            return letter
        return None

    def _end_stroke(self, t):
        # The pen really went up a couple of frames ago, while the finger was already changing
        # pose. Those last points are a "tail", not part of the letter, so cut them off.
        cut = self._raw_change_t - self.cfg.trim_s
        stroke = [(x, y) for pt_t, x, y in self.current if pt_t <= cut]
        if path_length(stroke) >= self.cfg.min_stroke_len_px:
            self.strokes.append(stroke)
        self.current = None
        self.pen_up_t = t
