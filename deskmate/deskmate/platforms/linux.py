"""Linux actions (X11 / most desktops). Uses notify-send, loginctl, xset and xdotool if installed."""

import subprocess

from . import Platform, have


class Linux(Platform):
    name = "Linux"
    mod_key = "ctrl"

    def notify(self, title, message):
        if not (have("notify-send") and self._run("notify-send", title, message)):
            super().notify(title, message)

    def lock_screen(self):
        if have("loginctl") and self._run("loginctl", "lock-session"):
            return
        if have("xdg-screensaver"):
            self._run("xdg-screensaver", "lock")

    def sleep_display(self):
        if have("xset"):
            self._run("xset", "dpms", "force", "off")

    def frontmost_app(self):
        if not have("xdotool"):
            return None
        try:
            out = subprocess.run(["xdotool", "getactivewindow", "getwindowclassname"],
                                 capture_output=True, text=True, timeout=2)
            return out.stdout.strip() or None
        except (OSError, subprocess.SubprocessError):
            return None
