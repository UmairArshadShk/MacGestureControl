"""Builders for synthetic observations, so features can be tested without a camera."""

import copy

from deskmate.config import DEFAULTS
from deskmate.core import Stats
from deskmate.observation import (Body, Face, Hand, L_ANKLE, L_EAR, L_HIP, L_KNEE, L_SHOULDER, L_WRIST,
                                  NOSE, Observation, R_ANKLE, R_EAR, R_HIP, R_KNEE, R_SHOULDER, R_WRIST)


def cfg(**overrides):
    c = copy.deepcopy(DEFAULTS)
    for section, values in overrides.items():
        c[section].update(values)
    return c


def stats(tmp_path):
    return Stats(directory=tmp_path, today="2026-01-01")


def face(yaw=0.0, pitch=0.45, blink=0.0, width=0.2, cx=0.5, cy=0.35, roll=0.0):
    box = (cx - width / 2, cy - width * 0.65, cx + width / 2, cy + width * 0.65)
    return Face(box=box, mouth=(cx, cy + width * 0.35), yaw=yaw, pitch=pitch, roll=roll, blink=blink)


def body(nose_y=0.35, shoulder_tilt=0.0, wrists_y=0.9, ear_y=0.33, ear_tilt=0.0, knee_bend=0.0, visible=1.0):
    pts = [(0.5, 0.5)] * 33
    pts[NOSE] = (0.5, nose_y)
    pts[L_EAR], pts[R_EAR] = (0.43, ear_y - ear_tilt), (0.57, ear_y + ear_tilt)
    pts[L_SHOULDER], pts[R_SHOULDER] = (0.35, 0.6 - shoulder_tilt), (0.65, 0.6 + shoulder_tilt)
    pts[L_WRIST], pts[R_WRIST] = (0.3, wrists_y), (0.7, wrists_y)
    pts[L_HIP], pts[R_HIP] = (0.4, 1.0), (0.6, 1.0)
    # knees bend forward (x) as knee_bend goes 0 -> 1
    pts[L_KNEE], pts[R_KNEE] = (0.4 + 0.25 * knee_bend, 1.3), (0.6 + 0.25 * knee_bend, 1.3)
    pts[L_ANKLE], pts[R_ANKLE] = (0.4, 1.6), (0.6, 1.6)
    return Body(points=pts, world=None, visible=[visible] * 33)


def hand(at=(0.8, 0.8), pose="other"):
    x, y = at
    return Hand(tips=[(x + dx, y) for dx in (-0.02, -0.01, 0, 0.01, 0.02)], palm=(x, y + 0.05), pose=pose)


def obs(t, faces=None, hands=None, body=None, camera_ok=True):
    return Observation(t=t, camera_ok=camera_ok, faces=faces or [], hands=hands or [], body=body)


def you(t, **kw):
    """You at the desk, looking at the screen, sitting well."""
    return obs(t, faces=[face(**kw)], body=body())


def feed(feature, frames):
    """Run frames through a feature; returns all events."""
    events = []
    for o in frames:
        events += feature.update(o)
    return events


def seconds(start, end, fps=10):
    n = int(round((end - start) * fps))
    return [start + i / fps for i in range(n)]
