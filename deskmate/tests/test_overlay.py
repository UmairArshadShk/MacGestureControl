"""The camera preview overlay and the posture readings it shows."""

import numpy as np

from deskmate.features.posture import Posture
from deskmate.hub import Hub
from deskmate.overlay import WIDTH, ascii_text, draw

from helpers import body, cfg, face, hand, obs, seconds, stats
from test_core import FakePlatform

FRAME = np.full((540, 960, 3), 90, np.uint8)


def test_posture_readings_compare_to_your_best(tmp_path):
    p = Posture(cfg(), stats(tmp_path))
    assert p.readings() is None                            # nothing learned yet
    for t in seconds(0, 6):
        p.update(obs(t, faces=[face()], body=body()))
    r = p.readings()
    assert abs(r["head_pct"] - 100) < 1 and abs(r["tilt_off"]) < 0.1 and abs(r["closer_pct"]) < 1
    p.update(obs(7, faces=[face(width=0.25)], body=body(nose_y=0.43)))
    r = p.readings()
    assert r["head_pct"] < r["head_limit_pct"] and r["closer_pct"] > 20


def test_calibration_progress(tmp_path):
    p = Posture(cfg(), stats(tmp_path))
    p.update(obs(0, body=body()))
    p.update(obs(2.5, body=body()))
    assert abs(p.calibration_progress(2.5) - 0.5) < 1e-9


def test_overlay_draws_every_situation(tmp_path):
    hub = Hub(cfg(), FakePlatform(), stats(tmp_path))
    situations = [
        obs(0),                                                           # nobody there
        obs(1, faces=[face()], body=body()),                              # calibrating
    ]
    for o in situations:
        hub.update(o)
        img = draw(FRAME, o, hub)
        assert img.shape[1] == WIDTH
    for t in seconds(1, 8):
        hub.update(obs(t, faces=[face()], body=body()))
    f = face()
    busy = obs(9, faces=[f, face(width=0.07, cx=0.9)], hands=[hand(at=f.mouth), hand(pose="open")],
               body=body(nose_y=0.43, shoulder_tilt=0.05))
    hub.update(busy)
    hub.toggle_exercise()
    hub.toggle_pause()
    img = draw(FRAME, busy, hub)
    assert img.shape[1] == WIDTH and img.dtype == np.uint8
    assert not np.array_equal(img, np.full_like(img, 90))                 # something was drawn


def test_ascii_text_for_opencv():
    assert ascii_text("Focused · 2m — ok… ×3") == "Focused - 2m - ok... x3"
