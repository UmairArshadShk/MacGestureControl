"""Offline tests for gestures.py using synthetic hand poses. Run: .venv/bin/python test_gestures.py"""

from gestures import GestureDetector, Config, classify_pose, is_pointing, tip_spread, extended_fingers, finger_reach

# A rough open right hand, palm facing camera, wrist at (0.5, 0.8), ~0.2 frame tall.
OPEN = [
    (0.50, 0.80),                                                  # 0 wrist
    (0.44, 0.76), (0.40, 0.71), (0.37, 0.66), (0.34, 0.62),        # thumb
    (0.45, 0.66), (0.44, 0.60), (0.44, 0.56), (0.44, 0.52),        # index
    (0.50, 0.65), (0.50, 0.58), (0.50, 0.54), (0.50, 0.50),        # middle
    (0.55, 0.66), (0.56, 0.60), (0.56, 0.56), (0.56, 0.53),        # ring
    (0.59, 0.68), (0.61, 0.63), (0.62, 0.60), (0.62, 0.57),        # pinky
]


def pinched():
    """Fingers stay fairly straight and lean in so all tips meet above the knuckles."""
    lm = list(OPEN)
    for i in (4, 8, 12, 16, 20):
        lm[i] = (0.50 + (i - 12) * 0.002, 0.53)
    return lm


def tight_fist():
    """Fist with the fingertips bunched together: tips close, but folded into the palm."""
    lm = list(OPEN)
    for t in (8, 12, 16, 20):
        lm[t] = (0.50 + (t - 14) * 0.004, 0.68)
    lm[4] = (0.49, 0.66)
    return lm


def fist():
    lm = list(OPEN)
    for t, k in ((8, 5), (12, 9), (16, 13), (20, 17)):
        lm[t] = (lm[k][0], lm[k][1] + 0.04)  # tips curled back down to the palm
    lm[4] = (0.47, 0.69)
    return lm


def pointing():
    """Index finger straight up, middle/ring/pinky folded into the palm, thumb tucked."""
    lm = list(OPEN)
    for t, k in ((12, 9), (16, 13), (20, 17)):
        lm[t] = (lm[k][0], lm[k][1] + 0.04)
    lm[4] = (0.47, 0.69)
    return lm


POINT = pointing()


def shift(lm, dx, dy=0.0):
    return [(x + dx, y + dy) for x, y in lm]


def run(frames, fps=30, worlds=None):
    det, events = GestureDetector(), []
    for i, lm in enumerate(frames):
        e = det.update(lm, i / fps, worlds[i] if worlds else None)
        if e:
            events.append(e)
    return events


def test_measurements():
    assert extended_fingers(OPEN) == 4
    assert tip_spread(OPEN) > 0.55, tip_spread(OPEN)
    assert tip_spread(pinched()) < 0.28, tip_spread(pinched())
    assert extended_fingers(fist()) == 0
    assert is_pointing(POINT)
    assert not is_pointing(OPEN) and not is_pointing(fist()) and not is_pointing(pinched())
    assert finger_reach(pinched()) > 0.55, finger_reach(pinched())
    assert finger_reach(tight_fist()) < 0.55, finger_reach(tight_fist())
    assert tip_spread(tight_fist()) < 0.28, tip_spread(tight_fist())


def test_swipe_left_and_right():
    # pointing fingertip moves 0.3 of the frame width in ~0.27s
    left = [shift(POINT, -0.0375 * i) for i in range(9)]
    right = [shift(POINT, 0.0375 * i) for i in range(9)]
    assert run(left) == ["swipe_left"], run(left)
    assert run(right) == ["swipe_right"], run(right)


def test_slow_drift_is_ignored():
    slow = [shift(POINT, 0.004 * i) for i in range(90)]  # 0.36 over 3 s
    assert run(slow) == []


def test_vertical_move_is_ignored():
    up = [shift(POINT, 0.01 * i, -0.04 * i) for i in range(9)]
    assert run(up) == []


def test_return_stroke_within_cooldown_is_ignored():
    there = [shift(POINT, 0.0375 * i) for i in range(9)]
    back = [shift(POINT, 0.3 - 0.0375 * i) for i in range(9)]
    assert run(there + back) == ["swipe_right"]


def test_pinch_fires_once():
    frames = [OPEN] * 5 + [pinched()] * 20
    assert run(frames) == ["pinch"]


def test_pinch_needs_open_hand_again():
    frames = [OPEN] * 5 + [pinched()] * 40 + [OPEN] * 5 + [pinched()] * 15
    assert run(frames) == ["pinch", "pinch"]


def test_fist_is_not_pinch_or_swipe():
    frames = [OPEN] * 5 + [shift(fist(), 0.03 * i) for i in range(15)]
    assert run(frames) == [], run(frames)


def test_lost_hand_resets():
    frames = [shift(POINT, -0.02 * i) for i in range(4)] + [None] + [shift(POINT, -0.08 - 0.02 * i) for i in range(4)]
    assert run(frames) == []


def test_tight_fist_is_not_pinch():
    assert run([OPEN] * 5 + [tight_fist()] * 30) == []


def test_fist_then_swipe_is_only_swipe():
    """Close the hand, then point and swipe: only the swipe fires."""
    frames = [OPEN] * 5 + [tight_fist()] * 15 + [POINT] * 3 + [shift(POINT, -0.0375 * i) for i in range(9)]
    assert run(frames) == ["swipe_left"], run(frames)


def test_brief_bunching_is_not_pinch():
    """Fingertips pass through 'together' for ~0.15 s while the hand changes shape."""
    frames = [OPEN] * 5 + [pinched()] * 5 + [POINT] * 3 + [shift(POINT, 0.0375 * i) for i in range(9)]
    assert run(frames) == ["swipe_right"], run(frames)


def test_moving_pinch_is_not_pinch():
    frames = [OPEN] * 5 + [shift(pinched(), 0.02 * i) for i in range(20)]
    assert run(frames) == [], run(frames)


def test_pinch_pointing_at_camera_uses_3d():
    """The reported bug: fingertips pointing toward the camera look short in the 2D image (like a
    fist), but the 3D points show the fingers are still reaching out, so it's a pinch."""
    looks_like_fist_2d = tight_fist()
    real_3d_pinch = [(x, y, 0.0) for x, y in pinched()]
    open_3d = [(x, y, 0.0) for x, y in OPEN]
    frames = [OPEN] * 5 + [looks_like_fist_2d] * 20
    worlds = [open_3d] * 5 + [real_3d_pinch] * 20
    assert run(frames, worlds=worlds) == ["pinch"], run(frames, worlds=worlds)


def test_open_hand_no_longer_swipes():
    frames = [shift(OPEN, -0.0375 * i) for i in range(9)]
    assert run(frames) == [], run(frames)


def test_two_fingers_do_not_swipe():
    two = list(POINT)
    two[12] = OPEN[12]                     # middle finger up as well
    frames = [shift(two, 0.0375 * i) for i in range(9)]
    assert run(frames) == [], run(frames)


def blend(a, b, k):
    """Pose k of the way from a to b (0 = a, 1 = b)."""
    return [(ax + (bx - ax) * k, ay + (by - ay) * k) for (ax, ay), (bx, by) in zip(a, b)]


def test_pinch_right_after_pointing_swipe():
    """Old bug: pinch only re-armed after a fully open hand, so swipe -> pinch never fired."""
    swipe = [shift(POINT, -0.0375 * i) for i in range(9)]
    wait = [shift(POINT, -0.3)] * 30                 # still pointing through the cooldown
    frames = swipe + wait + [pinched()] * 20
    assert run(frames) == ["swipe_left", "pinch"], run(frames)


def test_pinch_survives_glitchy_frames():
    """Every 4th frame the tracker sees the tips a bit apart: the hold keeps running."""
    glitch = blend(pinched(), OPEN, 0.5)
    frames = [OPEN] * 5 + ([pinched()] * 3 + [glitch]) * 8
    assert run(frames) == ["pinch"], run(frames)


def test_long_release_restarts_hold():
    frames = [OPEN] * 5 + [pinched()] * 5 + [OPEN] * 10 + [pinched()] * 5
    assert run(frames) == [], run(frames)


def test_status_explains_near_miss():
    det = GestureDetector()
    det.update(OPEN, 0.0)
    det.update(blend(pinched(), OPEN, 0.45), 0.1)    # tips close, but not close enough
    assert det.state.startswith("almost pinch"), det.state


# --- Poses, held gestures and modes -------------------------------------------------------------

def thumbs_up():
    lm = fist()
    lm[3], lm[4] = (0.40, 0.60), (0.40, 0.52)      # thumb pointing straight up
    return lm


def thumbs_down():
    lm = fist()
    lm[3], lm[4] = (0.40, 0.85), (0.40, 0.93)      # thumb pointing down
    return lm


def peace():
    lm = list(POINT)
    lm[12] = OPEN[12]                              # middle finger up as well
    return lm


def pose_of(lm):
    return classify_pose(lm, tip_spread(lm), finger_reach(lm), Config())


def test_pose_classifier():
    assert pose_of(OPEN) == "open"
    assert pose_of(POINT) == "point"
    assert pose_of(peace()) == "peace"
    assert pose_of(fist()) == "fist"
    assert pose_of(tight_fist()) == "fist"
    assert pose_of(thumbs_up()) == "thumbs_up"
    assert pose_of(thumbs_down()) == "thumbs_down"
    assert pose_of(pinched()) == "other"           # a pinch is not an open palm or a fist


def held(lm, seconds):
    return [lm] * int(seconds * 30)


def test_thumbs_up_steps_volume_while_held():
    # first step at 0.4 s, then every 0.3 s: 0.4, 0.7, 1.0, 1.3
    assert run(held(thumbs_up(), 1.4)) == ["volume_up"] * 4, run(held(thumbs_up(), 1.4))


def test_thumbs_down_lowers_volume():
    assert run(held(thumbs_down(), 0.5)) == ["volume_down"]


def test_short_thumbs_up_does_nothing():
    assert run(held(thumbs_up(), 0.3)) == []


def test_moving_thumbs_up_does_nothing():
    frames = [shift(thumbs_up(), 0.02 * i) for i in range(30)]
    assert run(frames) == [], run(frames)


def test_open_palm_held_plays_once():
    assert run(held(OPEN, 3.0)) == ["play_pause"]


def test_open_palm_needs_full_second():
    assert run(held(OPEN, 0.9)) == []


def test_peace_sign_turns_off_and_on():
    det, events = GestureDetector(), []
    frames = held(peace(), 1.1) + held(OPEN, 0.3)
    frames += held(thumbs_up(), 1.0) + [shift(POINT, -0.0375 * i) for i in range(9)] + held(pinched(), 0.6)
    frames += held(OPEN, 1.2) + held(peace(), 1.1)
    for i, lm in enumerate(frames):
        e = det.update(lm, i / 30)
        if e:
            events.append(e)
    assert events == ["disabled", "enabled"], events     # nothing else fires while off
    assert det.enabled


def test_holding_a_fist_does_nothing():
    """A fist is a resting/in-between pose now: holding it must never turn gestures off."""
    assert run(held(fist(), 3.0)) == []
    assert run(held(tight_fist(), 3.0)) == []


def test_peace_sign_needs_full_second():
    assert run(held(peace(), 0.9)) == []


def test_holding_a_pinch_triggers_nothing_else():
    """A long pinch must not count as a fist (turn off) or an open palm (play/pause)."""
    assert run([OPEN] * 5 + held(pinched(), 2.5)) == ["pinch"]


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
        print("ok ", t.__name__)
    print(f"{len(tests)} passed")
