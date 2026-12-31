"""Offline tests for air writing (ink.py, recognizer.py). Run: .venv/bin/python test_air_write.py"""

import math
import random
import statistics
import tempfile
from pathlib import Path

from ink import InkTracker, OneEuroFilter
from letters import SHAPES
from recognizer import Recognizer

FPS = 30


def no_user_file():
    return Path(tempfile.mkdtemp()) / "user_templates.json"


def builtin_only():
    return Recognizer(use_builtin=True, user_file=no_user_file())


def path(points, frames_per_segment=8):
    """Fingertip positions along a polyline, as a camera would see them frame by frame."""
    out = []
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        for i in range(frames_per_segment):
            k = i / frames_per_segment
            out.append((x0 + (x1 - x0) * k, y0 + (y1 - y0) * k))
    out.append(points[-1])
    return out


def feed(tracker, frames, t0=0.0):
    """frames: list of (pen_raw, point). Returns (letters, end_time)."""
    letters, t = [], t0
    for pen, pt in frames:
        letter = tracker.update(pen, pt, t)
        if letter:
            letters.append(letter)
        t += 1 / FPS
    return letters, t


def pen_down(points):
    return [(True, p) for p in points]


def pen_up(at, seconds):
    return [(False, at)] * int(seconds * FPS)


# --- One Euro filter -----------------------------------------------------------------------

def test_filter_reduces_jitter():
    rnd = random.Random(0)
    f = OneEuroFilter(min_cutoff=2.0, beta=0.02)
    raw = [100 + rnd.gauss(0, 2) for _ in range(120)]
    out = [f(x, i / FPS) for i, x in enumerate(raw)]
    assert statistics.stdev(out[20:]) < 0.6 * statistics.stdev(raw[20:])


def test_filter_follows_fast_motion():
    f = OneEuroFilter(min_cutoff=2.0, beta=0.02)
    out = [f(20.0 * i, i / FPS) for i in range(30)]        # 600 px/s sweep
    assert abs(out[-1] - 20.0 * 29) < 40, out[-1]           # lags by less than ~2 frames


# --- Ink tracker -----------------------------------------------------------------------------

def test_one_stroke_letter_after_pause():
    ink = InkTracker()
    l_shape = path([(100, 100), (100, 300), (220, 300)])
    letters, _ = feed(ink, pen_up((100, 100), 0.2) + pen_down(l_shape) + pen_up((220, 300), 1.0))
    assert len(letters) == 1 and len(letters[0]) == 1
    stroke = letters[0][0]
    assert math.dist(stroke[0], (100, 100)) < 15
    assert stroke[-1][0] > 180          # reached the end of the L's foot


def test_no_letter_before_pause():
    ink = InkTracker()
    letters, _ = feed(ink, pen_down(path([(0, 0), (0, 200)])) + pen_up((0, 200), 0.5))
    assert letters == [] and len(ink.strokes) == 1


def test_two_strokes_make_one_letter():
    ink = InkTracker()
    t_bar = path([(0, 0), (200, 0)])
    t_stem = path([(100, 0), (100, 250)])
    frames = pen_down(t_bar) + pen_up((150, 50), 0.3) + pen_down(t_stem) + pen_up((100, 250), 1.0)
    letters, _ = feed(ink, frames)
    assert len(letters) == 1 and len(letters[0]) == 2


def test_single_glitch_frame_does_not_split_stroke():
    ink = InkTracker()
    pts = path([(0, 0), (0, 300)], frames_per_segment=30)
    frames = pen_down(pts)
    frames[15] = (False, frames[15][1])                   # one misdetected frame
    letters, _ = feed(ink, frames + pen_up((0, 300), 1.0))
    assert len(letters) == 1 and len(letters[0]) == 1


def test_pose_change_tail_is_trimmed():
    """While the finger curls to lift the pen, the tip drops ~60 px. That tail must not be ink."""
    ink = InkTracker()
    stroke = path([(0, 0), (200, 0)])
    tail = [(False, (200, 20 * i)) for i in range(1, 4)]   # pose already changed, tip moving down
    letters, _ = feed(ink, pen_down(stroke) + tail + pen_up((200, 60), 1.0))
    ys = [y for _, y in letters[0][0]]
    assert max(ys) < 5, max(ys)


def test_tiny_blip_is_ignored():
    ink = InkTracker()
    letters, _ = feed(ink, pen_down([(50, 50), (52, 51), (53, 52)]) + pen_up((53, 52), 1.0))
    assert letters == []


def test_losing_the_hand_lifts_the_pen():
    ink = InkTracker()
    frames = pen_down(path([(0, 0), (0, 200)])) + [(True, None)] * int(1.0 * FPS)
    letters, _ = feed(ink, frames)
    assert len(letters) == 1


# --- Recognizer ------------------------------------------------------------------------------

def distort(strokes, rnd, scale=200):
    """Like a person's version of the letter: stretched, tilted, slanted, shaky."""
    sx, sy = rnd.uniform(0.8, 1.2), rnd.uniform(0.8, 1.2)
    rot, shear = math.radians(rnd.uniform(-10, 10)), rnd.uniform(-0.15, 0.15)
    out = []
    for s in strokes:
        pts = []
        for x, y in s:
            x = x + shear * y
            x, y = x * math.cos(rot) - y * math.sin(rot), x * math.sin(rot) + y * math.cos(rot)
            pts.append((scale * sx * x + rnd.gauss(0, 3), scale * sy * y + rnd.gauss(0, 3)))
        out.append(pts)
    return out


def test_builtin_letters_recognized_despite_distortion():
    rec, rnd = builtin_only(), random.Random(0)
    trials = [(label, distort(strokes, rnd)) for _ in range(3) for label, strokes in SHAPES.items()]
    correct = sum(rec.recognize(s)[0][0] == label for label, s in trials)
    assert correct / len(trials) >= 0.85, f"{correct}/{len(trials)}"


def test_stroke_order_and_direction_do_not_matter():
    rec = builtin_only()
    x_reversed = [[(1, 1), (0, 0)], [(0, 1), (1, 0)]]       # strokes drawn backwards, other order
    assert rec.recognize([[(200 * x, 200 * y) for x, y in s] for s in x_reversed])[0][0] == "X"


def test_teaching_a_custom_shape():
    """Teach mode: your own way of writing a letter gets recognized afterwards."""
    f = no_user_file()
    rec = Recognizer(use_builtin=True, user_file=f)
    my_star = [[(100, 0), (160, 200), (0, 70), (200, 70), (40, 200), (100, 0)]]   # five-point star
    rec.add_template("*", my_star)
    assert rec.recognize([[(x * 1.1 + 5, y * 0.9) for x, y in my_star[0]]])[0][0] == "*"
    # saved to disk and loaded by a fresh recognizer
    assert Recognizer(use_builtin=False, user_file=f).recognize(my_star)[0][0] == "*"


def test_end_to_end_fingertip_to_letter():
    """Fingertip positions -> ink tracker -> recognizer -> 'L'."""
    ink, rec = InkTracker(), builtin_only()
    rnd = random.Random(3)
    l_shape = [(x + rnd.gauss(0, 1.5), y + rnd.gauss(0, 1.5))
               for x, y in path([(300, 100), (300, 320), (440, 320)])]
    hold = pen_down([l_shape[-1]] * 4)                     # people stop briefly before lifting
    letters, _ = feed(ink, pen_down(l_shape) + hold + pen_up((440, 320), 1.0))
    assert math.dist(letters[0][0][-1], (440, 320)) < 15  # the trim only removed the still frames
    assert rec.recognize(letters[0])[0][0] == "L"


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
        print("ok ", t.__name__)
    print(f"{len(tests)} passed")
