"""Sending input to macOS: keyboard shortcuts and media keys.

All of these need Accessibility permission for the app you run Python from
(System Settings > Privacy & Security > Accessibility).
"""

import subprocess

import AppKit
import Quartz

# Virtual key codes for arrow keys
KEY_LEFT, KEY_RIGHT, KEY_DOWN, KEY_UP = 123, 124, 125, 126

# Media keys (from IOKit's ev_keymap.h)
MEDIA_VOLUME_UP, MEDIA_VOLUME_DOWN, MEDIA_PLAY_PAUSE = 0, 1, 16


def press_ctrl(key_code):
    """Ctrl+<key> through System Events, e.g. Ctrl+Right = next desktop.
    (Used by the command-line app; needs Automation permission for System Events too.)"""
    script = f'tell application "System Events" to key code {key_code} using control down'
    subprocess.Popen(["osascript", "-e", script])


# Arrow keys from a real keyboard carry these flags too; matching them keeps the system
# shortcuts (Move to next Space, Mission Control) recognizing the synthetic key press.
_ARROW_FLAGS = Quartz.kCGEventFlagMaskSecondaryFn | Quartz.kCGEventFlagMaskNumericPad


def press_ctrl_direct(key_code):
    """Ctrl+<arrow> posted straight into the event system. Only needs Accessibility permission."""
    for down in (True, False):
        event = Quartz.CGEventCreateKeyboardEvent(None, key_code, down)
        Quartz.CGEventSetFlags(event, Quartz.kCGEventFlagMaskControl | _ARROW_FLAGS)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)


def accessibility_granted(prompt=False):
    """Whether this app may send key presses. prompt=True shows the system dialog if not."""
    import HIServices
    if prompt:
        return bool(HIServices.AXIsProcessTrustedWithOptions({HIServices.kAXTrustedCheckOptionPrompt: True}))
    return bool(HIServices.AXIsProcessTrusted())


def _media_event(key, down):
    flags = 0xA00 if down else 0xB00       # NX_KEYDOWN / NX_KEYUP, shifted into place
    return AppKit.NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
        AppKit.NSEventTypeSystemDefined, (0, 0), flags, 0, 0, None, 8, (key << 16) | flags, -1)


def media_key(key):
    """Press a media key (volume, play/pause) exactly like the keyboard's F-row keys.
    macOS shows its usual volume overlay and sends play/pause to the active player."""
    for down in (True, False):
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, _media_event(key, down).CGEvent())

