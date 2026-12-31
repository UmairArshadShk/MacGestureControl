"""$P point-cloud recognizer (Vatavu, Anthony & Wobbrock, 2012) for handwritten letters.

Idea: forget stroke order and direction. Turn a drawing into a cloud of N evenly spaced points,
normalize its size and position, then find the template whose cloud is closest (each point
matched to its nearest unused partner). Small, no training, and it handles multi-stroke letters.
"""

import json
import math
from pathlib import Path

import numpy as np

from letters import SHAPES

N_POINTS = 32
USER_TEMPLATES = Path(__file__).parent / "templates" / "user_templates.json"


def _resample(strokes, n=N_POINTS):
    """n points spaced evenly along the drawing's total path. Never interpolates *between*
    strokes (the jump from one stroke's end to the next stroke's start isn't ink)."""
    strokes = [[tuple(map(float, p)) for p in s] for s in strokes if len(s) > 0]
    total = sum(math.dist(a, b) for s in strokes for a, b in zip(s, s[1:]))
    if total == 0:  # a single dot
        x, y = strokes[0][0]
        return np.array([(x, y)] * n)
    step = total / (n - 1)
    out = [strokes[0][0]]
    carried = 0.0
    for s in strokes:
        prev = s[0]
        for cur in s[1:]:
            d = math.dist(prev, cur)
            while carried + d >= step and len(out) < n:
                k = (step - carried) / d
                prev = (prev[0] + k * (cur[0] - prev[0]), prev[1] + k * (cur[1] - prev[1]))
                out.append(prev)
                d = math.dist(prev, cur)
                carried = 0.0
            carried += d
            prev = cur
    while len(out) < n:  # rounding can leave us one short
        out.append(strokes[-1][-1])
    return np.array(out[:n])


def normalize(strokes):
    """Resample, scale to a unit box (keeping the aspect ratio), and center on the centroid."""
    pts = _resample(strokes)
    size = max(np.ptp(pts[:, 0]), np.ptp(pts[:, 1])) or 1.0
    pts = (pts - pts.min(axis=0)) / size
    return pts - pts.mean(axis=0)


def _cloud_distance(dist, start):
    """Greedy matching: point i takes its nearest unmatched template point. Earlier matches are
    trusted more (weight falls from 1 to ~0), as in the $P paper."""
    n = dist.shape[0]
    unmatched = np.ones(n, dtype=bool)
    total = 0.0
    for k in range(n):
        i = (start + k) % n
        row = np.where(unmatched, dist[i], np.inf)
        j = int(row.argmin())
        unmatched[j] = False
        total += (1 - k / n) * row[j]
    return total


def greedy_cloud_match(a, b):
    """Distance between two normalized clouds (smaller = more alike)."""
    dist = np.linalg.norm(a[:, None, :] - b[None, :, :], axis=2)
    n = len(a)
    step = max(1, int(n ** 0.5))
    return min(min(_cloud_distance(dist, s), _cloud_distance(dist.T, s)) for s in range(0, n, step))


class Recognizer:
    def __init__(self, use_builtin=True, user_file=USER_TEMPLATES):
        self.user_file = Path(user_file)
        self.templates = []          # (label, cloud, source)
        if use_builtin:
            for label, strokes in SHAPES.items():
                self.templates.append((label, normalize(strokes), "builtin"))
        self.user = self._load_user()
        for label, strokes in self.user:
            self.templates.append((label, normalize(strokes), "user"))

    def _load_user(self):
        if not self.user_file.exists():
            return []
        data = json.loads(self.user_file.read_text())
        return [(d["label"], d["strokes"]) for d in data]

    def add_template(self, label, strokes, save=True):
        """Teach the recognizer one example of `label` (your own handwriting)."""
        strokes = [[[round(x, 1), round(y, 1)] for x, y in s] for s in strokes]
        self.user.append((label, strokes))
        self.templates.append((label, normalize(strokes), "user"))
        if save:
            self.user_file.parent.mkdir(exist_ok=True)
            self.user_file.write_text(json.dumps(
                [{"label": l, "strokes": s} for l, s in self.user], separators=(",", ":")))

    def count_user(self, label):
        return sum(1 for l, _ in self.user if l == label)

    def recognize(self, strokes, top=3):
        """Returns up to `top` (label, distance) pairs, best first. One entry per label."""
        if not self.templates or not strokes:
            return []
        cloud = normalize(strokes)
        best = {}
        for label, tmpl, _ in self.templates:
            d = greedy_cloud_match(cloud, tmpl)
            if d < best.get(label, math.inf):
                best[label] = d
        return sorted(best.items(), key=lambda kv: kv[1])[:top]
