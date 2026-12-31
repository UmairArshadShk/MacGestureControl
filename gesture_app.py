"""Gesture Control — macOS menu bar app.

Run from source:  .venv/bin/python gesture_app.py
Build the app:    ./build_app.sh   (creates dist/Gesture Control.app)
"""

import os
import sys
from pathlib import Path

# MediaPipe imports matplotlib, which builds a font cache on first use. The packaged app would
# otherwise put that cache in a new temp folder on every launch (slow start); keep it in Caches.
if getattr(sys, "frozen", False):
    _cache = Path.home() / "Library" / "Caches" / "Gesture Control" / "matplotlib"
    _cache.mkdir(parents=True, exist_ok=True)
    os.environ["MPLCONFIGDIR"] = str(_cache)

import AppKit  # noqa: E402
import objc
from Foundation import NSObject
from PyObjCTools import AppHelper

import permissions
from engine import GestureEngine
from settings import Settings
from settings_window import SettingsWindow
from preview_window import PreviewWindow
from ui_kit import on_action, symbol

APP_NAME = "Gesture Control"
VERSION = "1.0"


def resource(name):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    return base / "resources" / name


class Controller:
    """Owns the settings, the engine and every piece of UI. Lives on the main thread."""

    def __init__(self):
        self.settings = Settings.load()
        self.engine = GestureEngine(
            self.settings,
            on_event=lambda e, text: AppHelper.callAfter(self._on_event, e, text),
            on_status=lambda st: AppHelper.callAfter(self._on_status, st),
            on_frame=lambda jpg: AppHelper.callAfter(self._on_frame, jpg),
            on_error=lambda msg: AppHelper.callAfter(self._on_error, msg),
        )
        self.status = {}
        self.error = None
        self.indicator = None
        self.settings_window = SettingsWindow(self)
        self.preview = PreviewWindow(self)

    # --- Launch / quit ----------------------------------------------------------------------------

    def launch(self):
        AppKit.NSApp.setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)
        self._build_main_menu()
        self._build_status_item()
        self._sync_indicator()
        first_run = not self.settings.onboarded
        missing = permissions.camera_status() != "granted" or not permissions.accessibility_granted()
        if first_run or missing:
            self.open_settings()
            self.settings.onboarded = True
            self.settings.save()
        self.start_if_possible()
        self.refresh()

    def quit(self, *_):
        self.engine.stop()
        self.settings.save()
        AppKit.NSApp.terminate_(None)

    def start_if_possible(self):
        if not self.settings.enabled:
            self.engine.stop()
            return
        cam = permissions.camera_status()
        if cam == "granted":
            self.engine.start()
        elif cam == "undetermined":
            self.request_camera()

    def request_camera(self):
        permissions.request_camera(lambda granted: AppHelper.callAfter(self._camera_answered, granted))

    def _camera_answered(self, granted):
        if granted:
            self.start_if_possible()
        self.refresh()

    # --- Settings ---------------------------------------------------------------------------------

    def set_master(self, on):
        self.settings.enabled = on
        self.settings.save()
        if on:
            self.engine.resume()
            self.start_if_possible()
        else:
            self.engine.stop()
            self.status = {}
        self._sync_indicator()
        self.refresh()

    def toggle_master(self, *_):
        self.set_master(not self.settings.enabled)

    def resume(self, *_):
        self.engine.resume()
        self.refresh()

    def update_settings(self, **changes):
        for key, value in changes.items():
            setattr(self.settings, key, value)
        self.settings.save()
        self.engine.apply_settings(self.settings)
        if "gestures" in changes and not self.settings.gestures.get("toggle", True):
            self.engine.resume()          # no ✌️ gesture left to un-pause with, so don't stay paused
        if "show_indicator" in changes:
            self._sync_indicator()
        self.refresh()

    # --- Engine callbacks (already on the main thread) -------------------------------------------

    def _on_event(self, event, text):
        if event in ("enabled", "disabled"):
            self.refresh()
        elif not permissions.accessibility_granted() and self.indicator:
            self.indicator.set("Allow Accessibility in Settings to use gestures", "off")

    def _on_status(self, status):
        paused_changed = status.get("paused") != self.status.get("paused")
        self.status = status
        if self.indicator and self.settings.enabled:
            self.indicator.set(status["indicator_text"], status["indicator_kind"])
        self.preview.set_status(status)
        if paused_changed:
            self.refresh()

    def _on_frame(self, jpeg):
        self.preview.set_frame(jpeg)

    def _on_error(self, message):
        if message == self.error:
            return
        self.error = message
        if message and self.indicator:
            self.indicator.set("Camera unavailable", "off")
        if message:
            self.preview.set_status(self.status, message)
        self.refresh()

    # --- Status text shared by menu and settings -------------------------------------------------

    def state(self):
        """off | setup | error | paused | active"""
        if not self.settings.enabled:
            return "off"
        if permissions.camera_status() != "granted" or not permissions.accessibility_granted():
            return "setup"
        if self.error:
            return "error"
        if self.status.get("paused"):
            return "paused"
        return "active"

    def status_text(self):
        state = self.state()
        text = {
            "off": "Off — gestures and camera are stopped",
            "setup": "Needs permissions — see below",
            "error": self.error or "Camera unavailable",
            "paused": "Paused — hold ✌️ for a second to resume",
            "active": "Active — watching for gestures",
        }[state]
        color = {"active": AppKit.NSColor.systemGreenColor(), "paused": AppKit.NSColor.systemOrangeColor(),
                 "setup": AppKit.NSColor.systemOrangeColor(), "error": AppKit.NSColor.systemRedColor(),
                 "off": AppKit.NSColor.secondaryLabelColor()}[state]
        return text, color

    def app_icon(self):
        icns = resource("AppIcon.icns")
        if icns.exists():
            img = AppKit.NSImage.alloc().initWithContentsOfFile_(str(icns))
            if img is not None:
                return img
        return AppKit.NSApp.applicationIconImage()

    # --- Windows ------------------------------------------------------------------------------------

    def open_settings(self, *_):
        self.settings_window.show()

    def open_preview(self, *_):
        if not self.settings.enabled:
            self.set_master(True)
        self.preview.show()

    def about(self, *_):
        credits = AppKit.NSAttributedString.alloc().initWithString_(
            "Control your Mac with hand gestures.\nEverything runs on this Mac; video is never stored or sent.")
        AppKit.NSApp.orderFrontStandardAboutPanelWithOptions_({
            "ApplicationName": APP_NAME, "ApplicationVersion": VERSION, "Version": "",
            "Credits": credits, "ApplicationIcon": self.app_icon()})
        if AppKit.NSApp.respondsToSelector_("activate"):
            AppKit.NSApp.activate()
        else:
            AppKit.NSApp.activateIgnoringOtherApps_(True)

    def on_window_closed(self, window):
        # Stays a menu bar-only app: that's what lets its windows open on the current desktop,
        # even over a full-screen app (a Dock app's windows can't).
        pass

    # --- Floating indicator ------------------------------------------------------------------------

    def _sync_indicator(self):
        want = self.settings.show_indicator and self.settings.enabled
        if want and self.indicator is None:
            from indicator import Indicator
            self.indicator = Indicator(own_app=False)
            self.indicator.set("Gestures on · starting camera…", "on")
        elif want:
            self.indicator.show()
        elif self.indicator is not None:
            self.indicator.hide()

    # --- Menu bar ----------------------------------------------------------------------------------

    def _item(self, menu, title, callback=None, key=""):
        item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, None, key)
        if callback:
            on_action(item, callback)
        else:
            item.setEnabled_(False)
        menu.addItem_(item)
        return item

    def _build_status_item(self):
        self.status_item = AppKit.NSStatusBar.systemStatusBar().statusItemWithLength_(
            AppKit.NSVariableStatusItemLength)
        self.status_item.button().setToolTip_(APP_NAME)
        menu = AppKit.NSMenu.alloc().init()
        menu.setAutoenablesItems_(False)
        self.m_status = self._item(menu, "")
        menu.addItem_(AppKit.NSMenuItem.separatorItem())
        self.m_toggle = self._item(menu, "", self.toggle_master, "")
        self.m_resume = self._item(menu, "Resume Gestures", self.resume)
        menu.addItem_(AppKit.NSMenuItem.separatorItem())
        self._item(menu, "Camera Preview", self.open_preview)
        self._item(menu, "Settings…", self.open_settings, ",")
        menu.addItem_(AppKit.NSMenuItem.separatorItem())
        self._item(menu, f"About {APP_NAME}", self.about)
        self._item(menu, f"Quit {APP_NAME}", self.quit, "q")
        self.status_item.setMenu_(menu)

    def _build_main_menu(self):
        """Menu bar shown while a window is open (Settings, Close, Quit shortcuts)."""
        main = AppKit.NSMenu.alloc().init()
        app_item = AppKit.NSMenuItem.alloc().init()
        main.addItem_(app_item)
        app_menu = AppKit.NSMenu.alloc().initWithTitle_(APP_NAME)
        self._item(app_menu, f"About {APP_NAME}", self.about)
        app_menu.addItem_(AppKit.NSMenuItem.separatorItem())
        self._item(app_menu, "Settings…", self.open_settings, ",")
        app_menu.addItem_(AppKit.NSMenuItem.separatorItem())
        hide = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(f"Hide {APP_NAME}", "hide:", "h")
        app_menu.addItem_(hide)
        self._item(app_menu, f"Quit {APP_NAME}", self.quit, "q")
        app_item.setSubmenu_(app_menu)

        win_item = AppKit.NSMenuItem.alloc().init()
        main.addItem_(win_item)
        win_menu = AppKit.NSMenu.alloc().initWithTitle_("Window")
        close = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("Close", "performClose:", "w")
        win_menu.addItem_(close)
        mini = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("Minimize", "performMiniaturize:", "m")
        win_menu.addItem_(mini)
        win_item.setSubmenu_(win_menu)
        AppKit.NSApp.setMainMenu_(main)
        AppKit.NSApp.setWindowsMenu_(win_menu)

    def refresh(self):
        state = self.state()
        icon = {"active": "hand.raised.fill", "paused": "hand.raised", "off": "hand.raised.slash",
                "setup": "exclamationmark.triangle", "error": "exclamationmark.triangle"}[state]
        img = symbol(icon, 15)
        img.setTemplate_(True)                        # adapts to light/dark menu bar
        self.status_item.button().setImage_(img)
        text, _ = self.status_text()
        self.m_status.setTitle_(text)
        self.m_toggle.setTitle_("Turn Gestures Off" if self.settings.enabled else "Turn Gestures On")
        self.m_resume.setHidden_(state != "paused")
        self.settings_window.refresh()


class AppDelegate(NSObject):
    def applicationDidFinishLaunching_(self, note):
        self.controller = Controller()
        self.controller.launch()

    def applicationShouldHandleReopen_hasVisibleWindows_(self, app, has_visible):
        self.controller.open_settings()               # clicking the app again opens Settings
        return True

    def applicationWillTerminate_(self, note):
        self.controller.engine.stop()


def main():
    app = AppKit.NSApplication.sharedApplication()
    delegate = AppDelegate.alloc().init()
    app.setDelegate_(delegate)
    AppHelper.runEventLoop()


if __name__ == "__main__":
    main()
