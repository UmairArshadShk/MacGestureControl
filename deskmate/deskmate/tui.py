"""Terminal dashboard (rich) and keyboard shortcuts."""

import datetime as dt
import sys

from rich import box
from rich.console import Group
from rich.layout import Layout
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .core import fmt_duration

COLORS = {"ok": "green", "warn": "yellow", "bad": "red", "idle": "grey62"}
ICONS = {"posture": "🧍", "breaks": "☕", "focus": "🎯", "face_touch": "✋", "exercise": "💪",
         "auto_lock": "🔒", "privacy": "👀", "meeting": "🎥"}
LEVEL_STYLE = {"info": "cyan", "nudge": "yellow", "alert": "bold red"}
KEYS_HELP = ("[b]C[/b] calibrate posture   [b]X[/b] stretch break   [b]V[/b] camera preview   "
             "[b]P[/b] pause   [b]Q[/b] quit")


def feature_panel(feature):
    s = feature.status()
    body = Text(s.headline, style=f"bold {COLORS.get(s.level, 'white')}")
    for line in s.details:
        body.append("\n" + line, style="grey70")
    return Panel(body, title=f"{ICONS.get(feature.name, '')} {feature.title}", title_align="left",
                 border_style=COLORS.get(s.level, "white"), box=box.ROUNDED, padding=(0, 1))


def render(hub, fps=0.0, camera_ok=True, platform_name=""):
    header = Text.assemble(("DeskMate", "bold"), "  ·  ",
                           ("● watching" if camera_ok and not hub.paused else
                            "❚❚ paused" if hub.paused else "● camera unavailable",
                            "green" if camera_ok and not hub.paused else "yellow" if hub.paused else "red"),
                           f"  ·  {fps:4.1f} fps  ·  {platform_name}")

    grid = Table.grid(expand=True, padding=(0, 1))
    grid.add_column(ratio=1)
    grid.add_column(ratio=1)
    panels = [feature_panel(f) for f in hub.features.values()]
    for i in range(0, len(panels), 2):
        grid.add_row(*(panels[i:i + 2] + [Text("")] * (2 - len(panels[i:i + 2]))))

    log = Table.grid(padding=(0, 1))
    log.add_column(style="grey50", no_wrap=True)
    log.add_column()
    for e in list(hub.events)[:5]:
        log.add_row(dt.datetime.fromtimestamp(e.time).strftime("%H:%M"),
                    Text(e.message, style=LEVEL_STYLE.get(e.level, "white")))
    if not hub.events:
        log.add_row("", Text("Nothing yet. Nudges and alerts will show here.", style="grey50"))

    return Group(Panel(header, box=box.HEAVY, padding=(0, 1)), grid,
                 Panel(log, title="Recent", title_align="left", border_style="grey50", box=box.ROUNDED),
                 Text.from_markup(KEYS_HELP, style="grey62", justify="center"))


def stats_table(history):
    """Last days' numbers as a table: rows = metrics, columns = days."""
    rows = [
        ("Focused time", lambda d: fmt_duration(d.get("focus.focused_s", 0))),
        ("Distractions", lambda d: d.get("focus.distractions", 0)),
        ("Good posture", lambda d: _pct(d.get("posture.good_s", 0), d.get("posture.bad_s", 0))),
        ("Posture nudges", lambda d: d.get("posture.nudges", 0)),
        ("Breaks taken", lambda d: d.get("breaks.breaks", 0)),
        ("Longest sitting", lambda d: fmt_duration(d.get("breaks.longest_sit_s", 0))),
        ("Eye breaks", lambda d: d.get("breaks.eye_breaks", 0)),
        ("Face touches", lambda d: d.get("face_touch.face", 0) + d.get("face_touch.mouth", 0)),
        ("  at the mouth", lambda d: d.get("face_touch.mouth", 0)),
        ("Exercise reps", lambda d: sum(v for k, v in d.items() if k.startswith("exercise.") and k != "exercise.sessions")),
        ("Auto-locks", lambda d: d.get("auto_lock.locks", 0)),
        ("Privacy alerts", lambda d: d.get("privacy.alerts", 0)),
    ]
    table = Table(title="DeskMate — last 7 days", box=box.SIMPLE_HEAVY, header_style="bold")
    table.add_column("")
    for day, _ in history:
        label = "Today" if day == dt.date.today().isoformat() else dt.date.fromisoformat(day).strftime("%a %d")
        table.add_column(label, justify="right")
    for name, fn in rows:
        table.add_row(name, *[str(fn(d)) if d else "–" for _, d in history])
    return table


def _pct(good, bad):
    return f"{round(100 * good / (good + bad))}%" if good + bad > 60 else "–"


class KeyReader:
    """Non-blocking single-key reads from the terminal (macOS/Linux via termios, Windows via msvcrt)."""

    def __enter__(self):
        self.windows = sys.platform.startswith("win")
        if not self.windows and sys.stdin.isatty():
            import termios
            import tty
            self.fd = sys.stdin.fileno()
            self.old = termios.tcgetattr(self.fd)
            tty.setcbreak(self.fd)
        return self

    def get(self):
        if self.windows:
            import msvcrt
            return msvcrt.getwch().lower() if msvcrt.kbhit() else None
        if not sys.stdin.isatty():
            return None
        import select
        ready, _, _ = select.select([sys.stdin], [], [], 0)
        return sys.stdin.read(1).lower() if ready else None

    def __exit__(self, *exc):
        if not self.windows and sys.stdin.isatty():
            import termios
            termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old)
