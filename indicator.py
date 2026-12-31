"""A small floating status badge that stays on top and appears on every desktop (Space).

Built with AppKit (via pyobjc): a borderless, click-through panel at the top centre of the
main screen. Call pump() every frame so macOS gets a chance to draw it.
"""

import AppKit
import Quartz
from Foundation import NSDate

WIDTH, HEIGHT = 360, 38

# NSWindowCollectionBehavior flags
CAN_JOIN_ALL_SPACES = 1 << 0
STATIONARY = 1 << 4
IGNORES_CYCLE = 1 << 6
FULL_SCREEN_AUXILIARY = 1 << 8

COLORS = {
    "on": (0.20, 0.75, 0.35),
    "off": (0.55, 0.55, 0.55),
    "event": (0.95, 0.75, 0.20),
}


class Indicator:
    def __init__(self, own_app=False):
        """own_app=True when nothing else (like an OpenCV window) has set up the Cocoa app."""
        self.app = AppKit.NSApplication.sharedApplication()
        if own_app:
            self.app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)  # no Dock icon
            self.app.finishLaunching()

        screen = AppKit.NSScreen.mainScreen().frame()
        x = screen.origin.x + (screen.size.width - WIDTH) / 2
        y = screen.origin.y + screen.size.height - HEIGHT - 40          # just below the menu bar
        rect = AppKit.NSMakeRect(x, y, WIDTH, HEIGHT)

        style = AppKit.NSWindowStyleMaskBorderless | AppKit.NSWindowStyleMaskNonactivatingPanel
        panel = AppKit.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            rect, style, AppKit.NSBackingStoreBuffered, False)
        panel.setLevel_(AppKit.NSStatusWindowLevel)                       # above normal windows
        panel.setCollectionBehavior_(CAN_JOIN_ALL_SPACES | STATIONARY | IGNORES_CYCLE | FULL_SCREEN_AUXILIARY)
        panel.setIgnoresMouseEvents_(True)                                # clicks pass through
        panel.setOpaque_(False)
        panel.setHasShadow_(True)
        panel.setBackgroundColor_(AppKit.NSColor.clearColor())
        panel.setHidesOnDeactivate_(False)

        content = panel.contentView()
        content.setWantsLayer_(True)
        content.layer().setCornerRadius_(HEIGHT / 2)
        content.layer().setBackgroundColor_(Quartz.CGColorCreateGenericRGB(0.08, 0.08, 0.08, 0.82))

        self.dot = AppKit.NSView.alloc().initWithFrame_(AppKit.NSMakeRect(14, (HEIGHT - 12) / 2, 12, 12))
        self.dot.setWantsLayer_(True)
        self.dot.layer().setCornerRadius_(6)
        content.addSubview_(self.dot)

        self.label = AppKit.NSTextField.labelWithString_("")
        self.label.setFrame_(AppKit.NSMakeRect(34, (HEIGHT - 20) / 2, WIDTH - 48, 20))
        self.label.setFont_(AppKit.NSFont.systemFontOfSize_weight_(14, AppKit.NSFontWeightMedium))
        self.label.setTextColor_(AppKit.NSColor.whiteColor())
        self.label.setLineBreakMode_(AppKit.NSLineBreakByTruncatingTail)
        content.addSubview_(self.label)

        self.panel = panel
        self._shown = None
        panel.orderFrontRegardless()

    def set(self, text, kind="on"):
        if self._shown == (text, kind):
            return
        self._shown = (text, kind)
        r, g, b = COLORS.get(kind, COLORS["on"])
        self.dot.layer().setBackgroundColor_(Quartz.CGColorCreateGenericRGB(r, g, b, 1.0))
        self.label.setStringValue_(text)
        self.panel.display()

    def pump(self):
        """Process pending window-system events so the badge redraws (needed without OpenCV windows)."""
        while True:
            event = self.app.nextEventMatchingMask_untilDate_inMode_dequeue_(
                AppKit.NSEventMaskAny, NSDate.distantPast(), AppKit.NSDefaultRunLoopMode, True)
            if event is None:
                break
            self.app.sendEvent_(event)

    def show(self):
        self.panel.orderFrontRegardless()

    def hide(self):
        self.panel.orderOut_(None)

    def close(self):
        self.panel.orderOut_(None)


def progress_bar(fraction, width=8):
    filled = int(round(fraction * width))
    return "▮" * filled + "▯" * (width - filled)
