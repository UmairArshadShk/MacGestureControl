"""Offline tests for the app's logic: settings, per-gesture switches, engine status and actions.
Run: .venv/bin/python test_app_logic.py"""

import json
import tempfile
from pathlib import Path

import engine
from gestures import ALL_GESTURES, Config, GestureDetector
from settings import Settings
from test_gestures import OPEN, POINT, held, peace, pinched, run, shift, thumbs_up


def tmp_file():
    return Path(tempfile.mkdtemp()) / "settings.json"


# --- Settings ----------------------------------------------------------------------------------

def test_defaults_have_every_gesture_on():
    s = Settings()
    assert s.enabled and s.active_gestures() == set(ALL_GESTURES)


def test_save_and_load_round_trip():
    f = tmp_file()
    s = Settings()
    s.gestures["volume"] = False
    s.invert_swipe, s.camera_index, s.swipe_sensitivity = True, 1, 0.2
    s.save(f)
    t = Settings.load(f)
    assert t.gestures["volume"] is False and t.invert_swipe and t.camera_index == 1
    assert abs(t.swipe_sensitivity - 0.2) < 1e-9


def test_missing_or_broken_file_gives_defaults():
    assert Settings.load(tmp_file()) == Settings()
    f = tmp_file()
    f.write_text("{not json")
    assert Settings.load(f) == Settings()


def test_unknown_keys_are_ignored_and_new_gestures_default_on():
    f = tmp_file()
    f.write_text(json.dumps({"enabled": False, "mystery": 1, "gestures": {"swipe": False, "bogus": True}}))
    s = Settings.load(f)
    assert s.enabled is False and not hasattr(s, "mystery")
    assert s.gestures["swipe"] is False and s.gestures["pinch"] is True and "bogus" not in s.gestures


def test_sensitivity_maps_to_swipe_distance():
    assert abs(Settings(swipe_sensitivity=0.0).swipe_min_dx - 0.14) < 1e-9     # long flick
    assert abs(Settings(swipe_sensitivity=1.0).swipe_min_dx - 0.05) < 1e-9     # short flick
    assert abs(Settings().swipe_min_dx - 0.08) < 0.002                          # the tuned default
    assert Settings(swipe_sensitivity=5).swipe_min_dx == 0.05                   # clamped


def test_apply_to_config():
    s = Settings(swipe_sensitivity=1.0)
    s.gestures["pinch"] = False
    cfg = s.apply_to(Config())
    assert "pinch" not in cfg.gestures and "swipe" in cfg.gestures and cfg.swipe_min_dx == 0.05


# --- Per-gesture switches ---------------------------------------------------------------------

def run_with(gestures_off, frames):
    cfg = Config()
    cfg.gestures = set(ALL_GESTURES) - set(gestures_off)
    det, events = GestureDetector(cfg), []
    for i, lm in enumerate(frames):
        e = det.update(lm, i / 30)
        if e:
            events.append(e)
    return events


SWIPE = [shift(POINT, -0.0375 * i) for i in range(9)]


def test_switches_turn_off_only_their_gesture():
    assert run_with([], SWIPE) == ["swipe_left"]
    assert run_with(["swipe"], SWIPE) == []
    assert run_with(["pinch"], [OPEN] * 5 + held(pinched(), 1.0)) == []
    assert run_with(["volume"], held(thumbs_up(), 1.0)) == []
    assert run_with(["play_pause"], held(OPEN, 2.0)) == []
    assert run_with(["toggle"], held(peace(), 2.0)) == []
    # the others keep working
    assert run_with(["volume"], SWIPE) == ["swipe_left"]
    assert run_with(["swipe"], [OPEN] * 5 + held(pinched(), 1.0)) == ["pinch"]


def test_turning_off_toggle_while_paused_cannot_resume_by_gesture():
    """If the peace-sign switch is off, only the app can resume (no stuck-on surprises)."""
    cfg = Config()
    det = GestureDetector(cfg)
    for i, lm in enumerate(held(peace(), 1.1)):
        det.update(lm, i / 30)
    assert not det.enabled
    cfg.gestures.discard("toggle")
    for i, lm in enumerate(held(peace(), 2.0)):
        det.update(lm, 2 + i / 30)
    assert not det.enabled


# --- Engine helpers ---------------------------------------------------------------------------

def test_indicator_status_texts():
    det = GestureDetector()
    assert engine.indicator_status(det, "", False) == ("Gestures on · no hand", "on")
    assert engine.indicator_status(det, "Volume +", True) == ("Volume +", "event")
    for i, lm in enumerate(held(peace(), 0.5)):
        det.update(lm, i / 30)
    text, kind = engine.indicator_status(det, "", False)
    assert text.startswith("Pause gestures") and "▮" in text
    det.enabled = False
    det.hold_progress = None
    assert engine.indicator_status(det, "", False) == ("Paused · hold ✌️ to resume", "off")


def test_perform_sends_the_right_keys(monkeypatch=None):
    sent = []
    real = engine.macos.press_ctrl_direct, engine.macos.media_key
    engine.macos.press_ctrl_direct = lambda k: sent.append(("ctrl", k))
    engine.macos.media_key = lambda k: sent.append(("media", k))
    try:
        m = engine.macos
        engine.perform("swipe_left", invert=False)
        engine.perform("swipe_left", invert=True)
        engine.perform("pinch", invert=False)
        engine.perform("volume_up", invert=False)
        engine.perform("play_pause", invert=False)
    finally:
        engine.macos.press_ctrl_direct, engine.macos.media_key = real
    assert sent == [("ctrl", m.KEY_RIGHT), ("ctrl", m.KEY_LEFT), ("ctrl", m.KEY_UP),
                    ("media", m.MEDIA_VOLUME_UP), ("media", m.MEDIA_PLAY_PAUSE)]


def test_model_is_bundled_path_exists_from_source():
    assert Path(engine.model_path()).exists()


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
        print("ok ", t.__name__)
    print(f"{len(tests)} passed")
