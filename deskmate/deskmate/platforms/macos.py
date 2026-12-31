"""macOS actions. Key presses (meeting shortcuts, lock) need Accessibility permission for the
terminal app you run DeskMate from."""

from . import Platform


def _quote(text):
    return text.replace("\\", "\\\\").replace('"', '\\"')


class MacOS(Platform):
    name = "macOS"
    mod_key = "cmd"

    def notify(self, title, message):
        script = f'display notification "{_quote(message)}" with title "{_quote(title)}" sound name "Glass"'
        if not self._run("osascript", "-e", script):
            super().notify(title, message)

    def lock_screen(self):
        try:
            self.press("ctrl+cmd+q")             # the system "Lock Screen" shortcut
        except Exception:
            self._run("pmset", "displaysleepnow")  # locks if a password is required after sleep

    def sleep_display(self):
        self._run("pmset", "displaysleepnow")

    def frontmost_app(self):
        """Owner of the frontmost normal window (works without an app run loop)."""
        try:
            import Quartz
        except ImportError:
            return None
        windows = Quartz.CGWindowListCopyWindowInfo(
            Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
            Quartz.kCGNullWindowID) or []
        for w in windows:                        # front to back
            if w.get("kCGWindowLayer") == 0 and w.get("kCGWindowOwnerName"):
                return str(w["kCGWindowOwnerName"])
        return None
