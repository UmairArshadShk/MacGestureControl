"""Windows actions, using built-in Windows APIs (no extra installs)."""

import ctypes

from . import Platform

_BALLOON = r"""
Add-Type -AssemblyName System.Windows.Forms
$n = New-Object System.Windows.Forms.NotifyIcon
$n.Icon = [System.Drawing.SystemIcons]::Information
$n.Visible = $true
$n.ShowBalloonTip(5000, '{title}', '{message}', 'Info')
Start-Sleep -Seconds 6
$n.Dispose()
"""


class Windows(Platform):
    name = "Windows"
    mod_key = "ctrl"

    def notify(self, title, message):
        script = _BALLOON.format(title=title.replace("'", "''"), message=message.replace("'", "''"))
        import subprocess
        try:
            subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script])
        except OSError:
            super().notify(title, message)

    def lock_screen(self):
        ctypes.windll.user32.LockWorkStation()

    def sleep_display(self):
        HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER = 0xFFFF, 0x0112, 0xF170
        ctypes.windll.user32.PostMessageW(HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, 2)

    def frontmost_app(self):
        """Title of the foreground window, e.g. 'Zoom Meeting' or '... | Microsoft Teams'."""
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value or None
