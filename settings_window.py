"""The Settings window: master switch, per-gesture switches, swipe options, general options and
permissions, styled like macOS System Settings."""

import AppKit
import objc
from Foundation import NSObject

import permissions
from ui_kit import (bring_to_front, BLUE, GREEN, GREY, H, ON, ORANGE, PURPLE, TEAL, FlippedView, button, card,
                    fill_width, fixed_size, icon_tile, label, no_autoresize, on_action, pin, row,
                    secondary, section_title, stack, status_pill, switch, symbol)

WIDTH, HEIGHT = 600, 760

GESTURE_ROWS = [
    ("swipe", "arrow.left.arrow.right", BLUE, "Switch desktops",
     "Point with your index finger and flick it left or right."),
    ("pinch", "rectangle.3.group", PURPLE, "Mission Control",
     "Bring all five fingertips together. Pinch again to close."),
    ("volume", "speaker.wave.2.fill", ORANGE, "Volume",
     "Thumbs up or thumbs down. Keep holding to keep changing it."),
    ("play_pause", "playpause.fill", GREEN, "Play / Pause",
     "Hold an open palm still for one second."),
    ("toggle", "pause.circle.fill", GREY, "Pause with peace sign",
     "Hold ✌️ for one second to pause gestures, and again to resume."),
]


class _WindowDelegate(NSObject):
    def initWithOwner_(self, owner):
        self = objc.super(_WindowDelegate, self).init()
        if self is None:
            return None
        self.owner = owner
        return self

    def windowDidBecomeKey_(self, note):
        self.owner.refresh()

    def windowWillClose_(self, note):
        self.owner.closed()


class SettingsWindow:
    def __init__(self, controller):
        """controller provides: settings, update_settings(), set_master(on), open_preview(),
        request_camera(), status_text(), on_window_closed(window)."""
        self.c = controller
        self.window = None
        self._timer = None

    # --- Public ---------------------------------------------------------------------------------

    def show(self):
        if self.window is None:
            self._build()
        self.refresh()
        bring_to_front(self.window)
        if self._timer is None:   # keep permission rows fresh while the window is open
            self._timer = AppKit.NSTimer.scheduledTimerWithTimeInterval_repeats_block_(
                1.5, True, lambda t: self.refresh())

    @property
    def visible(self):
        return self.window is not None and self.window.isVisible()

    def refresh(self):
        if self.window is None:
            return
        s = self.c.settings
        self.master.setState_(ON if s.enabled else 0)
        text, color = self.c.status_text()
        self.status_label.setStringValue_(text)
        self.status_label.setTextColor_(color)
        for key, sw in self.gesture_switches.items():
            sw.setState_(ON if s.gestures.get(key, True) else 0)
            sw.setEnabled_(s.enabled)
        self._refresh_permissions()

    def closed(self):
        if self._timer is not None:
            self._timer.invalidate()
            self._timer = None
        self.c.on_window_closed(self.window)

    # --- Building -------------------------------------------------------------------------------

    def _build(self):
        style = (AppKit.NSWindowStyleMaskTitled | AppKit.NSWindowStyleMaskClosable
                 | AppKit.NSWindowStyleMaskMiniaturizable | AppKit.NSWindowStyleMaskFullSizeContentView)
        win = AppKit.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            AppKit.NSMakeRect(0, 0, WIDTH, HEIGHT), style, AppKit.NSBackingStoreBuffered, False)
        win.setTitle_("Gesture Control")
        win.setTitlebarAppearsTransparent_(True)
        win.setTitleVisibility_(AppKit.NSWindowTitleHidden)
        win.setReleasedWhenClosed_(False)
        win.setMinSize_((520, 480))
        win.setMaxSize_((720, 2000))
        win.center()
        win.setFrameAutosaveName_("SettingsWindow")
        self.delegate = _WindowDelegate.alloc().initWithOwner_(self)
        win.setDelegate_(self.delegate)

        # Scrollable content
        scroll = AppKit.NSScrollView.alloc().init()
        scroll.setHasVerticalScroller_(True)
        scroll.setDrawsBackground_(False)
        scroll.setAutohidesScrollers_(True)
        win.contentView().addSubview_(scroll)
        pin(scroll, win.contentView())
        doc = no_autoresize(FlippedView.alloc().init())
        scroll.setDocumentView_(doc)
        clip = scroll.contentView()
        AppKit.NSLayoutConstraint.activateConstraints_([
            doc.leadingAnchor().constraintEqualToAnchor_(clip.leadingAnchor()),
            doc.trailingAnchor().constraintEqualToAnchor_(clip.trailingAnchor()),
            doc.topAnchor().constraintEqualToAnchor_(clip.topAnchor()),
        ])

        blocks = [
            self._header(),
            self._setup_banner(),
            section_title("Gestures"),
            self._gestures_card(),
            section_title("Swiping"),
            self._swipe_card(),
            section_title("General"),
            self._general_card(),
            section_title("Permissions"),
            self._permissions_card(),
            self._footer(),
        ]
        content = stack(blocks, spacing=8, insets=(46, 24, 24, 24))
        doc.addSubview_(content)
        pin(content, doc)
        fill_width(blocks, content, margin=24)
        self.window = win

    def _header(self):
        icon = AppKit.NSImageView.imageViewWithImage_(self.c.app_icon())
        fixed_size(icon, 64, 64)
        title = label("Gesture Control", 22, AppKit.NSFontWeightBold)
        self.status_label = label("", 12.5, AppKit.NSFontWeightMedium)
        text = stack([title, self.status_label], spacing=3)
        text.setHuggingPriority_forOrientation_(1, H)
        self.master = switch(self.c.settings.enabled, lambda s: self.c.set_master(s.state() == ON))
        self.master.setControlSize_(AppKit.NSControlSizeRegular)
        return stack([icon, text, self.master], H, spacing=16, insets=(0, 4, 6, 4))

    def _setup_banner(self):
        """Shown at the top until both permissions are granted."""
        self.banner_cam = button("Allow Camera…", lambda b: self._fix("camera"), primary=True)
        self.banner_ax = button("Allow Accessibility…", lambda b: self._fix("accessibility"))
        text = stack([label("Finish setting up", 13, AppKit.NSFontWeightSemibold),
                      secondary("Gesture Control needs to see your hand and press keys for you. "
                                "Video is processed on this Mac and never stored or sent anywhere.")],
                     spacing=3)
        text.setHuggingPriority_forOrientation_(1, H)
        tile = icon_tile("hand.raised.fill", ORANGE, 34)
        top = stack([tile, text], H, spacing=12)
        buttons = stack([self.banner_cam, self.banner_ax], H, spacing=8)
        self.banner = card([stack([top, buttons], spacing=12, insets=(14, 14, 14, 14))])
        return self.banner

    def _gestures_card(self):
        self.gesture_switches = {}
        rows = []
        for key, sym, color, title, subtitle in GESTURE_ROWS:
            sw = switch(self.c.settings.gestures.get(key, True),
                        lambda s, k=key: self._set_gesture(k, s.state() == ON))
            self.gesture_switches[key] = sw
            rows.append(row([icon_tile(sym, color)], title, subtitle, sw))
        return card(rows)

    def _swipe_card(self):
        s = self.c.settings
        seg = no_autoresize(AppKit.NSSegmentedControl.segmentedControlWithLabels_trackingMode_target_action_(
            ["Natural", "Inverted"], AppKit.NSSegmentSwitchTrackingSelectOne, None, None))
        seg.setSelectedSegment_(1 if s.invert_swipe else 0)
        on_action(seg, lambda c: self.c.update_settings(invert_swipe=c.selectedSegment() == 1))
        direction = row([icon_tile("hand.point.left.fill", TEAL)], "Direction",
                        "Natural works like the trackpad: move your hand left to reveal the "
                        "desktop on the right.", seg)

        slider = no_autoresize(AppKit.NSSlider.sliderWithValue_minValue_maxValue_target_action_(
            s.swipe_sensitivity, 0.0, 1.0, None, None))
        slider.setContinuous_(False)
        slider.setNumberOfTickMarks_(5)
        fixed_size(slider, 150)
        on_action(slider, lambda c: self.c.update_settings(swipe_sensitivity=float(c.doubleValue())))
        ends = stack([secondary("Long flick", 10.5, False), secondary("Short flick", 10.5, False)],
                     H, spacing=60)
        sens = row([icon_tile("dial.medium.fill", TEAL)], "Sensitivity",
                   "How far your finger must travel to switch desktops.",
                   stack([slider, ends], spacing=2, align=AppKit.NSLayoutAttributeCenterX))
        return card([direction, sens])

    def _general_card(self):
        s = self.c.settings
        popup = no_autoresize(AppKit.NSPopUpButton.alloc().initWithFrame_pullsDown_(
            AppKit.NSMakeRect(0, 0, 200, 26), False))
        names = permissions.camera_names()
        popup.addItemsWithTitles_(names)
        popup.selectItemAtIndex_(min(s.camera_index, len(names) - 1))
        on_action(popup, lambda p: self.c.update_settings(camera_index=int(p.indexOfSelectedItem())))
        camera = row([icon_tile("camera.fill", GREY)], "Camera", None, popup, min_height=44)

        badge = row([icon_tile("capsule.fill", BLUE)], "Floating status badge",
                    "Shows gesture status and actions at the top of the screen, on every desktop.",
                    switch(s.show_indicator, lambda w: self.c.update_settings(show_indicator=w.state() == ON)))

        login_switch = switch(permissions.login_item_enabled(), self._set_login)
        login_sub = "Start Gesture Control automatically when you log in."
        if not permissions.login_item_supported():
            login_switch.setEnabled_(False)
            login_sub = "Available in the installed app."
        login = row([icon_tile("power", GREEN)], "Open at login", login_sub, login_switch)
        self.login_switch = login_switch
        return card([camera, badge, login])

    def _permissions_card(self):
        self.cam_status = no_autoresize(AppKit.NSStackView.alloc().init())
        self.ax_status = no_autoresize(AppKit.NSStackView.alloc().init())
        self.cam_button = button("Allow…", lambda b: self._fix("camera"))
        self.ax_button = button("Allow…", lambda b: self._fix("accessibility"))
        cam = row([icon_tile("video.fill", BLUE)], "Camera",
                  "To see your hand. Processed on this Mac only.",
                  stack([self.cam_status, self.cam_button], H, spacing=10))
        ax = row([icon_tile("accessibility", BLUE)], "Accessibility",
                 "To press keys for you, like Ctrl+→ and the volume keys.",
                 stack([self.ax_status, self.ax_button], H, spacing=10))
        return card([cam, ax])

    def _footer(self):
        preview = button("Open Camera Preview", lambda b: self.c.open_preview(), symbol_name="video")
        hint = secondary("Use the preview to check how your gestures are recognised.", 11, False)
        hint.setContentHuggingPriority_forOrientation_(1, H)
        return stack([hint, preview], H, spacing=12, insets=(14, 4, 0, 4))

    # --- Behaviour ------------------------------------------------------------------------------

    def _set_gesture(self, key, on):
        gestures = dict(self.c.settings.gestures)
        gestures[key] = on
        self.c.update_settings(gestures=gestures)

    def _set_login(self, sw):
        ok, error = permissions.set_login_item(sw.state() == ON)
        if not ok:
            sw.setState_(ON if permissions.login_item_enabled() else 0)
            alert = AppKit.NSAlert.alloc().init()
            alert.setMessageText_("Couldn't change Open at Login")
            alert.setInformativeText_(error or "Try moving Gesture Control to your Applications folder.")
            alert.beginSheetModalForWindow_completionHandler_(self.window, None)

    def _fix(self, kind):
        if kind == "camera":
            if permissions.camera_status() == "undetermined":
                self.c.request_camera()
            else:
                permissions.open_pane("camera")
        else:
            if not permissions.accessibility_granted(prompt=True):
                permissions.open_pane("accessibility")

    def _refresh_permissions(self):
        cam = permissions.camera_status()
        ax = permissions.accessibility_granted()
        self._set_status(self.cam_status, cam == "granted", "Not decided" if cam == "undetermined" else None)
        self._set_status(self.ax_status, ax)
        self.cam_button.setHidden_(cam == "granted")
        self.cam_button.setTitle_("Allow…" if cam == "undetermined" else "Open Settings…")
        self.ax_button.setHidden_(ax)
        self.banner.setHidden_(cam == "granted" and ax)
        self.banner_cam.setHidden_(cam == "granted")
        self.banner_ax.setHidden_(ax)

    @staticmethod
    def _set_status(container, ok, text=None):
        for v in list(container.arrangedSubviews()):
            container.removeView_(v)
        container.addArrangedSubview_(status_pill("Allowed" if ok else (text or "Not allowed"),
                                                  GREEN if ok else ORANGE))
