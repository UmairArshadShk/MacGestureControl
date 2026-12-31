"""Hub, config, stats, hold timer, dashboard and the vision helper functions."""

import json
import math

from rich.console import Console

from deskmate import config as config_mod
from deskmate.core import Event, Hold, Stats, fmt_duration
from deskmate.hub import Hub
from deskmate.platforms import DryRun, Platform
from deskmate.tui import render, stats_table
from deskmate.vision import face_from_landmarks, hand_pose

from helpers import cfg, face, hand, obs, seconds, stats, you


class FakePlatform(Platform):
    name = "test"

    def __init__(self):
        super().__init__(log=lambda m: None)
        self.calls = []
        self.front = None

    def notify(self, title, message):
        self.calls.append(("notify", message))

    def lock_screen(self):
        self.calls.append(("lock",))

    def sleep_display(self):
        self.calls.append(("sleep",))

    def press(self, combo):
        self.calls.append(("keys", combo))

    def frontmost_app(self):
        return self.front


# --- Hub ------------------------------------------------------------------------------------------

def test_hub_runs_enabled_features_only(tmp_path):
    c = cfg()
    c["features"]["meeting"] = False
    hub = Hub(c, FakePlatform(), stats(tmp_path))
    assert "meeting" not in hub.features and len(hub.features) == 7


def test_hub_carries_out_actions(tmp_path):
    p = FakePlatform()
    hub = Hub(cfg(), p, stats(tmp_path))
    for e in (Event("x", "hi", action=("notify",)), Event("x", "bye", action=("lock",)),
              Event("x", "k", action=("keys", "mod+d")), Event("x", "z", action=("sleep_display",))):
        hub.handle(e)
    assert p.calls == [("notify", "hi"), ("lock",), ("keys", "mod+d"), ("sleep",)]


def test_notifications_can_be_switched_off(tmp_path):
    p = FakePlatform()
    c = cfg()
    c["notifications"] = False
    Hub(c, p, stats(tmp_path)).handle(Event("x", "hi", action=("notify",)))
    assert p.calls == []


def test_failed_action_is_reported_not_raised(tmp_path):
    p = FakePlatform()
    p.lock_screen = lambda: (_ for _ in ()).throw(OSError("nope"))
    hub = Hub(cfg(), p, stats(tmp_path))
    hub.handle(Event("x", "bye", action=("lock",)))
    assert "Couldn't lock" in hub.events[0].message


def test_hub_end_to_end_auto_lock_and_pause(tmp_path):
    p = FakePlatform()
    hub = Hub(cfg(), p, stats(tmp_path))
    for t in seconds(0, 5):
        hub.update(you(t))
    hub.toggle_pause()
    for t in seconds(5, 100):
        hub.update(obs(t))
    assert ("lock",) not in p.calls                     # paused: nothing happens
    hub.toggle_pause()
    for t in seconds(100, 200):
        hub.update(obs(t))
    assert p.calls.count(("lock",)) == 1


def test_hub_tells_meeting_which_app_is_in_front(tmp_path):
    p = FakePlatform()
    p.front = "zoom.us"
    hub = Hub(cfg(), p, stats(tmp_path))
    f = face()
    for t in seconds(0, 3):
        hub.update(obs(t, faces=[f], hands=[hand(at=(0.8, f.mouth[1] - 0.15), pose="open")]))
    assert ("keys", "mod+shift+a") in p.calls


def test_exercise_command(tmp_path):
    hub = Hub(cfg(), FakePlatform(), stats(tmp_path))
    hub.toggle_exercise()
    assert hub.needs_full_body_rate
    hub.toggle_exercise()
    assert not hub.needs_full_body_rate


def test_dry_run_logs_instead_of_acting():
    logged = []
    d = DryRun(FakePlatform(), log=logged.append)
    d.lock_screen()
    d.press("mod+shift+a")
    assert logged == ["(dry run) would lock the screen", "(dry run) would press ctrl+shift+a"]


# --- Config and stats -----------------------------------------------------------------------------

def test_config_merges_user_overrides(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"posture": {"tilt_deg": 20}, "features": {"meeting": False}}))
    c = config_mod.load(path)
    assert c["posture"]["tilt_deg"] == 20 and c["posture"]["head_drop"] == 0.15
    assert c["features"]["meeting"] is False and c["features"]["posture"] is True


def test_stats_persist_per_day(tmp_path):
    s = Stats(directory=tmp_path, today="2026-01-01")
    s.add("focus.focused_s", 30)
    s.inc("privacy.alerts")
    s.max("focus.longest_streak_s", 10)
    s.max("focus.longest_streak_s", 5)
    s.save()
    again = Stats(directory=tmp_path, today="2026-01-01")
    assert again.get("focus.focused_s") == 30 and again.get("focus.longest_streak_s") == 10


def test_hold_timer():
    h = Hold(1.0, grace=0.3)
    fired = [h.update(True, t) for t in seconds(0, 2)]
    assert fired.count(True) == 1
    h2 = Hold(1.0, grace=0.3)
    ts = seconds(0, 1.5)
    fired = [h2.update(not (0.5 <= t < 0.7), t) for t in ts]          # 0.2 s dropout survives
    assert fired.count(True) == 1


def test_fmt_duration():
    assert fmt_duration(42) == "42s" and fmt_duration(125) == "2m 05s"
    assert fmt_duration(1500) == "25m" and fmt_duration(3720) == "1h 02m"


# --- Dashboard ------------------------------------------------------------------------------------

def test_dashboard_renders_every_feature(tmp_path):
    hub = Hub(cfg(), FakePlatform(), stats(tmp_path))
    for t in seconds(0, 3):
        hub.update(you(t))
    hub.handle(Event("posture", "Slouching. Sit up tall.", "nudge"))
    console = Console(record=True, width=120)
    console.print(render(hub, fps=9.8, camera_ok=True, platform_name="test"))
    text = console.export_text()
    for title in ("Posture", "Breaks & eyes", "Focus", "Face touching", "Exercise", "Auto-lock",
                  "Privacy", "Meeting gestures", "Slouching. Sit up tall.", "calibrate posture"):
        assert title in text, title


def test_stats_table_renders(tmp_path):
    s = stats(tmp_path)
    s.add("focus.focused_s", 3600)
    console = Console(record=True, width=140)
    console.print(stats_table(s.history(7)))
    assert "Focused time" in console.export_text()


# --- Vision helpers -------------------------------------------------------------------------------

def mesh(nose_dx=0.0, nose_y=0.45):
    lm = [(0.5, 0.4)] * 478
    lm[234], lm[454] = (0.4, 0.4), (0.6, 0.4)          # face sides
    lm[33], lm[263] = (0.44, 0.35), (0.56, 0.35)       # eye corners
    lm[1] = (0.5 + nose_dx, nose_y)                    # nose tip
    lm[152] = (0.5, 0.55)                              # chin
    lm[13], lm[14] = (0.5, 0.49), (0.5, 0.51)          # lips
    lm[10] = (0.5, 0.25)
    return lm


def test_face_signals():
    f = face_from_landmarks(mesh(), {"eyeBlinkLeft": 0.8, "eyeBlinkRight": 0.6})
    assert abs(f.yaw) < 1e-9 and abs(f.roll) < 1e-9 and abs(f.blink - 0.7) < 1e-9
    assert f.mouth == (0.5, 0.5)
    assert face_from_landmarks(mesh(nose_dx=0.05)).yaw > 0.4               # head turned
    assert face_from_landmarks(mesh(nose_y=0.5)).pitch > face_from_landmarks(mesh()).pitch   # looking down


OPEN = [(0.50, 0.80), (0.44, 0.76), (0.40, 0.71), (0.37, 0.66), (0.34, 0.62), (0.45, 0.66), (0.44, 0.60),
        (0.44, 0.56), (0.44, 0.52), (0.50, 0.65), (0.50, 0.58), (0.50, 0.54), (0.50, 0.50), (0.55, 0.66),
        (0.56, 0.60), (0.56, 0.56), (0.56, 0.53), (0.59, 0.68), (0.61, 0.63), (0.62, 0.60), (0.62, 0.57)]


def test_hand_poses():
    assert hand_pose(OPEN) == "open"
    fist = list(OPEN)
    for t, k in ((8, 5), (12, 9), (16, 13), (20, 17)):
        fist[t] = (fist[k][0], fist[k][1] + 0.04)
    fist[4] = (0.47, 0.69)
    assert hand_pose(fist) == "fist"
    thumbs = list(fist)
    thumbs[3], thumbs[4] = (0.40, 0.60), (0.40, 0.52)
    assert hand_pose(thumbs) == "thumbs_up"
    point = list(OPEN)
    for t, k in ((12, 9), (16, 13), (20, 17)):
        point[t] = (point[k][0], point[k][1] + 0.04)
    assert hand_pose(point) == "point"
