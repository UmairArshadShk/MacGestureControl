"""2. Breaks and eye strain.

- Sitting time: how long you've been at the desk without a real break (being away for a couple of
  minutes counts as a break). Reminds you to stand up.
- 20-20-20 rule: every 20 minutes of screen time, look ~20 feet away for 20 seconds. Looking away
  (or closing your eyes, or leaving) for 20 s counts, so the reminder clears itself.
- Blink rate: people blink less when staring at screens. Nudges you if it stays low.
"""

from collections import deque

from ..core import Event, Hold, fmt_duration
from . import Feature, Status


class Breaks(Feature):
    name, title = "breaks", "Breaks & eyes"

    def __init__(self, cfg, stats):
        super().__init__(cfg, stats)
        c = self.cfg
        self.session_start = None
        self.last_present = None
        self.last_stand_nudge = None
        self.eye_start = None
        self.eye_reminded = None
        self.away_hold = Hold(c["eye_break_s"], grace=0.5)
        self.blinks = deque()
        self.blink_closed = False
        self.watch_start = None
        self.low_blink = Hold(120)
        self.last_blink_nudge = -1e9
        self.rate = None

    def update(self, obs):
        t, c, events = obs.t, self.cfg, []
        face = obs.face
        looking = face is not None and abs(face.yaw) < 0.35 and face.blink < 0.8

        # --- Sitting session ---------------------------------------------------------------
        if obs.present:
            if self.session_start is None:
                self.session_start = t
                self.last_stand_nudge = None
            self.last_present = t
        elif self.session_start is not None and t - self.last_present >= c["away_counts_as_break_s"]:
            self.stats.inc("breaks.breaks")
            self.stats.max("breaks.longest_sit_s", self.last_present - self.session_start)
            self.session_start = None
        if self.session_start is not None and obs.present:
            sitting = t - self.session_start
            due = c["stand_after_min"] * 60
            since = None if self.last_stand_nudge is None else t - self.last_stand_nudge
            if sitting >= due and (since is None or since >= c["stand_repeat_min"] * 60):
                self.last_stand_nudge = t
                self.stats.inc("breaks.stand_reminders")
                events.append(Event(self.name, f"You've been sitting for {fmt_duration(sitting)}. "
                                               "Stand up and move for a couple of minutes.", "nudge", ("notify",)))

        # --- 20-20-20 eye breaks -------------------------------------------------------------
        if self.eye_start is None and looking:
            self.eye_start = t
        if self.eye_start is not None:
            if self.away_hold.update(not looking, t):
                if self.eye_reminded is not None:
                    events.append(Event(self.name, "Eye break done. Nice.", "info"))
                self.stats.inc("breaks.eye_breaks")
                self.eye_start, self.eye_reminded = None, None
            elif t - self.eye_start >= c["eye_every_min"] * 60 and (
                    self.eye_reminded is None or t - self.eye_reminded >= 300):
                self.eye_reminded = t
                self.stats.inc("breaks.eye_reminders")
                events.append(Event(self.name, "20-20-20: look at something far away for 20 seconds.",
                                    "nudge", ("notify",)))

        # --- Blink rate -----------------------------------------------------------------------
        if face is not None and abs(face.yaw) < 0.35:
            if self.watch_start is None:
                self.watch_start = t
            if face.blink > 0.5 and not self.blink_closed:
                self.blink_closed = True
                self.blinks.append(t)
                self.stats.inc("breaks.blinks")
            elif face.blink < 0.3:
                self.blink_closed = False
        else:
            self.watch_start = None
        while self.blinks and t - self.blinks[0] > 60:
            self.blinks.popleft()
        self.rate = len(self.blinks) if self.watch_start is not None and t - self.watch_start >= 60 else None
        low = self.rate is not None and self.rate < c["low_blink_per_min"]
        if self.low_blink.update(low, t) and t - self.last_blink_nudge >= c["blink_cooldown_s"]:
            self.last_blink_nudge = t
            self.stats.inc("breaks.blink_nudges")
            events.append(Event(self.name, f"You're blinking only {self.rate} times a minute. "
                                           "Blink slowly a few times.", "nudge", ("notify",)))
        return events

    def status(self):
        c = self.cfg
        if self.session_start is None or self.last_present is None:
            return Status("Away", "idle", [f"Breaks today: {self.stats.get('breaks.breaks')}"])
        sitting = self.last_present - self.session_start
        stand_in = c["stand_after_min"] * 60 - sitting
        level = "warn" if stand_in <= 0 else "ok"
        lines = [f"Stand up in {fmt_duration(stand_in)}" if stand_in > 0 else "Time to stand up!"]
        if self.eye_start is not None:
            eye_in = c["eye_every_min"] * 60 - (self.last_present - self.eye_start)
            lines.append(f"Eye break in {fmt_duration(eye_in)}" if eye_in > 0 else "Eye break due: look away 20 s")
            if eye_in <= 0:
                level = "warn"
        lines.append(f"Blinks: {self.rate}/min" if self.rate is not None else "Blinks: measuring…")
        return Status(f"Sitting {fmt_duration(sitting)}", level, lines)
