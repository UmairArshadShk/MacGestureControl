"""The 8 features, driven by synthetic observations."""

from deskmate.features.auto_lock import AutoLock
from deskmate.features.breaks import Breaks
from deskmate.features.exercise import Exercise
from deskmate.features.face_touch import FaceTouch, touch_zone
from deskmate.features.focus import Focus
from deskmate.features.meeting import Meeting
from deskmate.features.posture import Posture
from deskmate.features.privacy import Privacy

from helpers import body, cfg, face, feed, hand, obs, seconds, stats, you


# --- 1. Posture ---------------------------------------------------------------------------------

def sitting(t, **body_kw):
    return obs(t, faces=[face()], body=body(**body_kw))


def test_posture_calibrates_then_reports_good(tmp_path):
    p = Posture(cfg(), stats(tmp_path))
    assert feed(p, [sitting(t) for t in seconds(0, 10)]) == []
    assert p.baseline is not None and p.status().headline == "Good"


def test_posture_nudges_once_after_sustained_slouch(tmp_path):
    p = Posture(cfg(), stats(tmp_path))
    feed(p, [sitting(t) for t in seconds(0, 6)])
    short = feed(p, [sitting(t, nose_y=0.43) for t in seconds(6, 16)])        # 10 s: not yet
    assert short == []
    events = feed(p, [sitting(t, nose_y=0.43) for t in seconds(16, 60)])      # past 20 s
    assert len(events) == 1 and "Slouching" in events[0].message
    assert "Slouching" in p.status().headline


def test_posture_cooldown_limits_nudges(tmp_path):
    p = Posture(cfg(), stats(tmp_path))
    feed(p, [sitting(t) for t in seconds(0, 6)])
    frames = []
    for start in range(6, 200, 40):         # slouch 30 s, sit up 10 s, repeat
        frames += [sitting(t, nose_y=0.43) for t in seconds(start, start + 30)]
        frames += [sitting(t) for t in seconds(start + 30, start + 40)]
    assert len(feed(p, frames)) == 1        # 5-minute cooldown


def test_posture_detects_too_close_and_leaning(tmp_path):
    p = Posture(cfg(nudge_after_s=1) if False else cfg(), stats(tmp_path))
    feed(p, [sitting(t) for t in seconds(0, 6)])
    p.update(obs(7, faces=[face(width=0.3)], body=body()))
    assert "Too close to the screen" in p.problems
    p.update(obs(8, faces=[face()], body=body(shoulder_tilt=0.05)))
    assert "Leaning to one side" in p.problems


def test_posture_ignores_frames_without_shoulders(tmp_path):
    p = Posture(cfg(), stats(tmp_path))
    assert feed(p, [obs(t, faces=[face()]) for t in seconds(0, 30)]) == []
    assert p.baseline is None


# --- 2. Breaks and eyes -------------------------------------------------------------------------

def test_stand_up_reminder_after_50_minutes(tmp_path):
    b = Breaks(cfg(), stats(tmp_path))
    events = feed(b, [you(t, blink=0.0) for t in seconds(0, 50 * 60 + 5, fps=1)])
    stand = [e for e in events if "sitting for" in e.message]
    assert len(stand) == 1


def test_leaving_for_two_minutes_counts_as_a_break(tmp_path):
    s = stats(tmp_path)
    b = Breaks(cfg(), s)
    feed(b, [you(t) for t in seconds(0, 30 * 60, fps=1)])
    feed(b, [obs(t) for t in seconds(30 * 60, 33 * 60, fps=1)])              # away 3 min
    feed(b, [you(t) for t in seconds(33 * 60, 34 * 60, fps=1)])
    assert s.get("breaks.breaks") == 1
    assert b.session_start >= 33 * 60                                         # timer restarted


def test_eye_break_reminder_and_auto_clear(tmp_path):
    b = Breaks(cfg(), stats(tmp_path))
    events = feed(b, [you(t) for t in seconds(0, 20 * 60 + 2, fps=2)])
    assert any("20-20-20" in e.message for e in events)
    done = feed(b, [you(t, yaw=0.8) for t in seconds(20 * 60 + 2, 20 * 60 + 25, fps=2)])
    assert any("Eye break done" in e.message for e in done)


def blinking(start, end, per_min, fps=10):
    frames, gap = [], 60.0 / per_min
    for t in seconds(start, end, fps):
        closed = (t % gap) < 0.15
        frames.append(you(t, blink=0.9 if closed else 0.0))
    return frames


def test_normal_blinking_no_nudge(tmp_path):
    b = Breaks(cfg(), stats(tmp_path))
    events = feed(b, blinking(0, 240, per_min=15))
    assert not any("blinking" in e.message for e in events)
    assert 13 <= b.rate <= 16


def test_low_blink_rate_nudge(tmp_path):
    b = Breaks(cfg(), stats(tmp_path))
    events = feed(b, blinking(0, 240, per_min=4))
    assert sum("blinking" in e.message for e in events) == 1


# --- 7. Focus -------------------------------------------------------------------------------------

def test_focus_counts_time_and_ignores_glances(tmp_path):
    s = stats(tmp_path)
    f = Focus(cfg(), s)
    feed(f, [you(t) for t in seconds(0, 60)])
    feed(f, [you(t, yaw=0.8) for t in seconds(60, 63)])                       # 3 s glance
    feed(f, [you(t) for t in seconds(63, 90)])
    assert s.get("focus.distractions") == 0
    assert s.get("focus.focused_s") > 85


def test_focus_distraction_when_looking_away_long(tmp_path):
    s = stats(tmp_path)
    f = Focus(cfg(), s)
    feed(f, [you(t) for t in seconds(0, 30)])
    feed(f, [you(t, yaw=0.8) for t in seconds(30, 45)])
    assert s.get("focus.distractions") == 1
    assert f.status().headline == "Looking away"


def test_focus_detects_looking_down_at_phone(tmp_path):
    s = stats(tmp_path)
    f = Focus(cfg(), s)
    feed(f, [you(t, pitch=0.45) for t in seconds(0, 30)])                     # learns baseline
    feed(f, [you(t, pitch=0.65) for t in seconds(30, 45)])
    assert f.status().headline.startswith("Looking down") and s.get("focus.distractions") == 1


def test_leaving_desk_is_not_a_distraction(tmp_path):
    s = stats(tmp_path)
    f = Focus(cfg(), s)
    feed(f, [you(t) for t in seconds(0, 30)])
    feed(f, [obs(t) for t in seconds(30, 90)])
    assert s.get("focus.distractions") == 0 and f.status().headline == "Away from desk"


# --- 3. Face touching -----------------------------------------------------------------------------

def test_touch_zones():
    f = face()
    assert touch_zone(f, [hand(at=f.mouth)]) == "mouth"
    assert touch_zone(f, [hand(at=(f.box[0] + 0.01, f.box[1] + 0.02))]) == "face"
    assert touch_zone(f, [hand(at=(0.9, 0.9))]) is None
    assert touch_zone(None, [hand(at=f.mouth)]) is None


def test_face_touch_counted_once_per_touch(tmp_path):
    s = stats(tmp_path)
    ft = FaceTouch(cfg(), s)
    f = face()
    touching = [obs(t, faces=[f], hands=[hand(at=f.mouth)]) for t in seconds(0, 3)]
    away = [obs(t, faces=[f], hands=[hand()]) for t in seconds(3, 4)]
    events = feed(ft, touching + away + [obs(t, faces=[f], hands=[hand(at=f.mouth)]) for t in seconds(4, 5)])
    assert len(events) == 2 and s.get("face_touch.mouth") == 2


def test_brief_pass_is_not_a_touch(tmp_path):
    ft = FaceTouch(cfg(), stats(tmp_path))
    f = face()
    frames = [obs(t, faces=[f], hands=[hand(at=f.mouth)]) for t in seconds(0, 0.2)]
    frames += [obs(t, faces=[f], hands=[hand()]) for t in seconds(0.2, 2)]
    assert feed(ft, frames) == []


# --- 4. Exercise ----------------------------------------------------------------------------------

def arm_reps(start, n, period=2.0, fps=10):
    frames = []
    for t in seconds(start, start + n * period, fps):
        up = ((t - start) % period) < period / 2
        frames.append(obs(t, faces=[face()], body=body(wrists_y=0.3 if up else 0.9)))
    return frames + [obs(start + n * period + 0.1, faces=[face()], body=body())]


def test_counts_arm_raises(tmp_path):
    s = stats(tmp_path)
    ex = Exercise(cfg(), s)
    ex.start("arm_raises", reps=20)
    feed(ex, arm_reps(0, 5))
    assert ex.counter.reps == 5 and s.get("exercise.arm_raises") == 5


def test_routine_moves_through_exercises_and_finishes(tmp_path):
    s = stats(tmp_path)
    ex = Exercise(cfg(), s)
    ex.start("stretch")
    t, events = 0.0, []
    # neck tilts: tilt the ear line beyond 15 degrees and back
    for i in range(6):
        for tilt in (0.0, 0.05, 0.0):
            for _ in range(5):
                events += ex.update(obs(t, faces=[face()], body=body(ear_tilt=tilt)))
                t += 0.1
    assert ex.plan[0][0] == "shoulder_shrugs"
    # shoulder shrugs: ears-to-shoulder distance shrinks (ears stay, shoulders rise)
    for _ in range(10):
        events += ex.update(obs(t, faces=[face()], body=body()))
        t += 0.1
    for i in range(8):
        for ear_y in (0.33, 0.45, 0.33):
            for _ in range(6):
                events += ex.update(obs(t, faces=[face()], body=body(ear_y=ear_y)))
                t += 0.1
    assert ex.plan[0][0] == "arm_raises"
    events += feed(ex, arm_reps(t, 8))
    assert not ex.active and any("complete" in e.message for e in events)
    assert s.get("exercise.sessions") == 1


def test_squats_from_knee_angle(tmp_path):
    ex = Exercise(cfg(), stats(tmp_path))
    ex.start("squats", reps=10)
    t = 0.0
    for _ in range(3):
        for bend in (0.0, 1.0, 0.0):
            for _ in range(8):
                ex.update(obs(t, body=body(knee_bend=bend)))
                t += 0.1
    assert ex.counter.reps == 3


def test_exercise_waits_when_body_not_visible(tmp_path):
    ex = Exercise(cfg(), stats(tmp_path))
    ex.start("arm_raises")
    feed(ex, [obs(t, body=body(visible=0.1, wrists_y=0.3 if int(t) % 2 else 0.9)) for t in seconds(0, 10)])
    assert ex.counter.reps == 0 and "in view" in ex.status().headline


# --- 5. Auto-lock ---------------------------------------------------------------------------------

def test_locks_once_after_leaving(tmp_path):
    a = AutoLock(cfg(), stats(tmp_path))
    feed(a, [you(t) for t in seconds(0, 5)])
    events = feed(a, [obs(t) for t in seconds(5, 200)])
    assert len(events) == 1 and events[0].action == ("lock",)
    feed(a, [you(t) for t in seconds(200, 201)])
    assert len(feed(a, [obs(t) for t in seconds(201, 300)])) == 1     # re-arms after you return


def test_never_locks_when_camera_fails(tmp_path):
    a = AutoLock(cfg(), stats(tmp_path))
    assert feed(a, [obs(t, camera_ok=False) for t in seconds(0, 300)]) == []


def test_coming_back_cancels_lock(tmp_path):
    a = AutoLock(cfg(), stats(tmp_path))
    events = feed(a, [obs(t) for t in seconds(0, 50)] + [you(t) for t in seconds(50, 52)]
                  + [obs(t) for t in seconds(52, 100)])
    assert events == []


# --- 6. Privacy -----------------------------------------------------------------------------------

def test_alert_when_someone_watches(tmp_path):
    p = Privacy(cfg(), stats(tmp_path))
    other = face(width=0.08, cx=0.8)
    events = feed(p, [obs(t, faces=[face(), other]) for t in seconds(0, 3)])
    assert len(events) == 1 and events[0].level == "alert" and events[0].action == ("notify",)


def test_no_alert_for_turned_away_face_or_brief_pass(tmp_path):
    p = Privacy(cfg(), stats(tmp_path))
    assert feed(p, [obs(t, faces=[face(), face(width=0.08, yaw=0.9)]) for t in seconds(0, 5)]) == []
    assert feed(p, [obs(t, faces=[face(), face(width=0.08)]) for t in seconds(5, 6)]) == []


def test_privacy_can_sleep_display(tmp_path):
    p = Privacy(cfg(privacy={"hold_s": 1.5, "cooldown_s": 60, "action": "sleep_display"}), stats(tmp_path))
    events = feed(p, [obs(t, faces=[face(), face(width=0.08)]) for t in seconds(0, 3)])
    assert events[0].action == ("sleep_display",)


# --- 8. Meeting gestures --------------------------------------------------------------------------

def raised_hand(t):
    f = face()
    return obs(t, faces=[f], hands=[hand(at=(0.8, f.mouth[1] - 0.15), pose="open")])


def test_meeting_ignored_without_meeting_app(tmp_path):
    m = Meeting(cfg(), stats(tmp_path))
    m.set_app("Slack")
    assert feed(m, [raised_hand(t) for t in seconds(0, 3)]) == []


def test_raised_hand_mutes_in_zoom(tmp_path):
    m = Meeting(cfg(), stats(tmp_path))
    m.set_app("zoom.us")
    events = feed(m, [raised_hand(t) for t in seconds(0, 3)])
    assert len(events) == 1 and events[0].action == ("keys", "mod+shift+a")


def test_thumbs_up_raises_hand_in_teams_window_title(tmp_path):
    m = Meeting(cfg(), stats(tmp_path))
    m.set_app("Weekly sync | Microsoft Teams")                     # Windows reports window titles
    events = feed(m, [obs(t, hands=[hand(pose="thumbs_up")]) for t in seconds(0, 2)])
    assert events[0].action == ("keys", "mod+shift+k")


def test_hand_raised_low_does_not_mute(tmp_path):
    m = Meeting(cfg(), stats(tmp_path))
    m.set_app("zoom.us")
    f = face()
    assert feed(m, [obs(t, faces=[f], hands=[hand(at=(0.8, 0.9), pose="open")]) for t in seconds(0, 3)]) == []


def test_browser_counts_as_meet_only_when_allowed(tmp_path):
    m = Meeting(cfg(), stats(tmp_path))
    m.set_app("Google Chrome")
    assert m.profile_name is None
    m2 = Meeting(cfg(meeting={"only_in_meeting_apps": False}), stats(tmp_path))
    m2.set_app("Google Chrome")
    assert m2.profile_name == "Google Meet"
