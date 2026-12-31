"""Camera Preview window: live camera view with the tracked hand and the recognised pose."""

import AppKit
import objc
from Foundation import NSData, NSObject

from ui_kit import bring_to_front, fixed_size, H, cg, label, no_autoresize, pin, secondary, stack


BAR = 44   # height of the status bar under the video


class _Delegate(NSObject):
    def initWithOwner_(self, owner):
        self = objc.super(_Delegate, self).init()
        if self is None:
            return None
        self.owner = owner
        return self

    def windowWillClose_(self, note):
        self.owner.closed()


class PreviewWindow:
    def __init__(self, controller):
        self.c = controller
        self.window = None

    @property
    def visible(self):
        return self.window is not None and self.window.isVisible()

    def show(self):
        if self.window is None:
            self._build()
        self.placeholder.setHidden_(False)
        bring_to_front(self.window)
        self.c.engine.set_preview(True)

    def _build(self):
        style = (AppKit.NSWindowStyleMaskTitled | AppKit.NSWindowStyleMaskClosable
                 | AppKit.NSWindowStyleMaskMiniaturizable | AppKit.NSWindowStyleMaskResizable)
        win = AppKit.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            AppKit.NSMakeRect(0, 0, 720, 405 + BAR), style, AppKit.NSBackingStoreBuffered, False)
        win.setTitle_("Camera Preview")
        win.setReleasedWhenClosed_(False)
        win.setContentAspectRatio_((720, 405 + BAR))
        win.setMinSize_((420, 300))
        win.center()
        win.setFrameAutosaveName_("PreviewWindow")
        self.delegate = _Delegate.alloc().initWithOwner_(self)
        win.setDelegate_(self.delegate)

        video = no_autoresize(AppKit.NSView.alloc().init())
        video.setWantsLayer_(True)
        video.layer().setBackgroundColor_(cg((0.06, 0.06, 0.07)))
        self.image = AppKit.NSImageView.alloc().init()
        self.image.setImageScaling_(AppKit.NSImageScaleProportionallyUpOrDown)
        video.addSubview_(self.image)
        pin(self.image, video)
        self.placeholder = label("Starting camera…", 14, AppKit.NSFontWeightMedium,
                                 AppKit.NSColor.colorWithWhite_alpha_(1, 0.6))
        video.addSubview_(self.placeholder)
        AppKit.NSLayoutConstraint.activateConstraints_([
            self.placeholder.centerXAnchor().constraintEqualToAnchor_(video.centerXAnchor()),
            self.placeholder.centerYAnchor().constraintEqualToAnchor_(video.centerYAnchor()),
        ])

        self.pose = label("No hand", 13, AppKit.NSFontWeightSemibold)
        self.state = secondary("", 12, False)
        self.state.setContentHuggingPriority_forOrientation_(1, H)
        bar = stack([self.pose, self.state], H, spacing=12, insets=(0, 14, 0, 14))
        fixed_size(bar, h=BAR)

        content = stack([video, bar], spacing=0)
        win.contentView().addSubview_(content)
        pin(content, win.contentView())
        AppKit.NSLayoutConstraint.activateConstraints_([
            video.widthAnchor().constraintEqualToAnchor_(content.widthAnchor()),
            bar.widthAnchor().constraintEqualToAnchor_(content.widthAnchor()),
        ])
        self.window = win

    def set_frame(self, jpeg):
        if not self.visible or not jpeg:
            return
        img = AppKit.NSImage.alloc().initWithData_(NSData.dataWithBytes_length_(jpeg, len(jpeg)))
        if img is not None:
            self.image.setImage_(img)
            self.placeholder.setHidden_(True)

    def set_status(self, status, message=None):
        if not self.visible:
            return
        if message:
            self.placeholder.setStringValue_(message)
            self.placeholder.setHidden_(False)
        self.pose.setStringValue_(status.get("pose") or "No hand")
        self.state.setStringValue_(status.get("indicator_text", ""))

    def closed(self):
        self.c.engine.set_preview(False)
        self.c.on_window_closed(self.window)
