"""Shared pieces for features: events, daily stats and a hold timer."""

import datetime as dt
import json
import time
from dataclasses import dataclass, field
from pathlib import Path

from .config import HOME

STATS_DIR = HOME / "stats"


@dataclass
class Event:
    feature: str
    message: str
    level: str = "info"            # info | nudge | alert
    action: tuple = ()             # e.g. ("notify",), ("lock",), ("keys", "mod+shift+a")
    time: float = field(default_factory=time.time)


class Stats:
    """Today's numbers, kept in ~/.deskmate/stats/YYYY-MM-DD.json. Continues where it left off
    if you restart the same day; starts fresh on a new day."""

    def __init__(self, directory=STATS_DIR, today=None):
        self.dir = Path(directory)
        self.fixed_day = today is not None          # tests pin a date; real use follows the calendar
        self.day = today or dt.date.today().isoformat()
        self.data = self._read(self.day)

    def _path(self, day):
        return self.dir / f"{day}.json"

    def _read(self, day):
        try:
            return json.loads(self._path(day).read_text())
        except (OSError, ValueError):
            return {}

    def _roll_day(self):
        if self.fixed_day:
            return
        today = dt.date.today().isoformat()
        if today != self.day:
            self.save()
            self.day, self.data = today, {}

    def add(self, key, amount):
        self._roll_day()
        self.data[key] = self.data.get(key, 0) + amount

    def inc(self, key):
        self.add(key, 1)

    def max(self, key, value):
        self._roll_day()
        self.data[key] = max(self.data.get(key, 0), value)

    def get(self, key, default=0):
        return self.data.get(key, default)

    def save(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self._path(self.day).with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, sort_keys=True))
        tmp.replace(self._path(self.day))

    def history(self, days=7):
        """[(date, data)] for the last `days` days, oldest first (today uses live numbers)."""
        out = []
        for i in range(days - 1, -1, -1):
            day = (dt.date.today() - dt.timedelta(days=i)).isoformat()
            out.append((day, self.data if day == self.day else self._read(day)))
        return out


class Hold:
    """Fires once when a condition has been true continuously for `seconds`; re-arms when it
    becomes false. Short dropouts (< grace) don't reset it."""

    def __init__(self, seconds, grace=0.0):
        self.seconds, self.grace = seconds, grace
        self.since = None
        self.last_true = None
        self.fired = False

    def update(self, condition, t):
        if condition:
            if self.since is None:
                self.since = t
            self.last_true = t
            if not self.fired and t - self.since >= self.seconds:
                self.fired = True
                return True
            return False
        if self.since is not None and self.last_true is not None and t - self.last_true <= self.grace:
            return False
        self.since, self.fired = None, False
        return False

    def progress(self, t):
        if self.since is None or self.fired:
            return 0.0
        return min((t - self.since) / self.seconds, 1.0)


def fmt_duration(seconds):
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m:02d}m"
    if m:
        return f"{m}m {s:02d}s" if m < 10 else f"{m}m"
    return f"{s}s"
