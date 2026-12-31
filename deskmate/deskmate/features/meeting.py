"""8. Meeting gestures for Zoom, Teams and Google Meet.

  Raised open hand ✋ (held 1 s)  -> mute / unmute
  Thumbs up 👍 (held 1 s)        -> raise / lower your hand in the meeting

Only active while a meeting app is the front window (configurable), using that app's shortcuts.
The hub tells this feature which app is in front via set_app().
"""

from ..core import Event, Hold
from . import Feature, Status


class Meeting(Feature):
    name, title = "meeting", "Meeting gestures"

    def __init__(self, cfg, stats):
        super().__init__(cfg, stats)
        self.app = None
        self.profile_name = None
        self.mute_hold = Hold(self.cfg["hold_s"], grace=0.2)
        self.hand_hold = Hold(self.cfg["hold_s"], grace=0.2)
        self.now = 0.0

    def set_app(self, app_name):
        """app_name: app or window title from the OS (matched by substring, case-insensitive,
        because Windows and Linux report window titles/classes rather than app names)."""
        c = self.cfg
        self.app = app_name
        self.profile_name = None
        if not app_name:
            return
        name = app_name.lower()
        for key in c["apps"]:
            if key.lower() in name:
                self.profile_name = key
                return
        if not c["only_in_meeting_apps"] and any(b.lower() in name for b in c.get("browsers", [])):
            self.profile_name = c.get("browser_app")

    def update(self, obs):
        self.now = obs.t
        if self.profile_name is None:
            self.mute_hold.update(False, obs.t)
            self.hand_hold.update(False, obs.t)
            return []
        face = obs.face
        head_y = face.mouth[1] if face else 0.5
        raised = any(h.pose == "open" and h.palm[1] < head_y for h in obs.hands)
        thumbs = any(h.pose == "thumbs_up" for h in obs.hands)
        profile = self.cfg["apps"][self.profile_name]
        if self.mute_hold.update(raised, obs.t):
            self.stats.inc("meeting.mute")
            return [Event(self.name, f"Mute toggled in {self.profile_name}", "info", ("keys", profile["mute"]))]
        if self.hand_hold.update(thumbs, obs.t):
            self.stats.inc("meeting.raise_hand")
            return [Event(self.name, f"Raise hand toggled in {self.profile_name}", "info",
                          ("keys", profile["raise_hand"]))]
        return []

    def status(self):
        if self.profile_name is None:
            return Status("Waiting for Zoom / Teams / Meet", "idle",
                          [f"Front app: {self.app}" if self.app else "Front app: unknown"])
        p = max(self.mute_hold.progress(self.now), self.hand_hold.progress(self.now))
        return Status(f"Active in {self.profile_name}", "ok",
                      ["✋ raised hand = mute · 👍 = raise hand" + (f"  {'▮' * int(p * 6)}" if p else "")])
