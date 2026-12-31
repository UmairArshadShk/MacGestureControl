"""Operating-system actions behind one small interface, so the rest of DeskMate is OS-independent."""

import shutil
import subprocess
import sys


class Platform:
    name = "generic"
    mod_key = "ctrl"                       # what "mod" means in shortcuts (Cmd on macOS)

    def __init__(self, log=print):
        self.log = log

    def notify(self, title, message):
        self.log(f"[{title}] {message}")

    def lock_screen(self):
        self.log("Lock screen is not supported on this system.")

    def sleep_display(self):
        self.log("Display sleep is not supported on this system.")

    def frontmost_app(self):
        return None

    def press(self, combo):
        """Press a shortcut like 'mod+shift+a' (all keys down, then up)."""
        from pynput.keyboard import Controller, Key
        names = {"cmd": Key.cmd, "ctrl": Key.ctrl, "shift": Key.shift, "alt": Key.alt, "option": Key.alt,
                 "enter": Key.enter, "space": Key.space, "esc": Key.esc}
        keys = []
        for part in combo.lower().split("+"):
            part = self.mod_key if part == "mod" else part
            keys.append(names.get(part, part))
        kb = Controller()
        for k in keys:
            kb.press(k)
        for k in reversed(keys):
            kb.release(k)

    @staticmethod
    def _run(*cmd):
        try:
            subprocess.run(cmd, check=False, capture_output=True, timeout=5)
            return True
        except (OSError, subprocess.SubprocessError):
            return False


class DryRun(Platform):
    """Logs what would happen instead of doing it (for trying DeskMate safely)."""
    name = "dry-run"

    def __init__(self, real, log=print):
        super().__init__(log)
        self.real = real
        self.mod_key = real.mod_key

    def notify(self, title, message):
        self.log(f"(dry run) notification: {message}")

    def lock_screen(self):
        self.log("(dry run) would lock the screen")

    def sleep_display(self):
        self.log("(dry run) would turn the display off")

    def press(self, combo):
        self.log(f"(dry run) would press {combo.replace('mod', self.mod_key)}")

    def frontmost_app(self):
        return self.real.frontmost_app()


def get_platform(dry_run=False, log=print):
    if sys.platform == "darwin":
        from .macos import MacOS as P
    elif sys.platform.startswith("win"):
        from .windows import Windows as P
    elif sys.platform.startswith("linux"):
        from .linux import Linux as P
    else:
        P = Platform
    real = P(log)
    return DryRun(real, log) if dry_run else real


def have(cmd):
    return shutil.which(cmd) is not None
