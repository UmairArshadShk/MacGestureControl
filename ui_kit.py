"""Small AppKit building blocks for a System Settings-style UI (cards, rows, icons, switches).

Everything is plain AppKit through PyObjC, laid out with NSStackView + Auto Layout, so it follows
the system appearance (light/dark mode, accent colour, accessibility text sizes) automatically.
"""

import objc
import AppKit
import Quartz
from Foundation import NSObject

H, V = AppKit.NSUserInterfaceLayoutOrientationHorizontal, AppKit.NSUserInterfaceLayoutOrientationVertical
ON, OFF = AppKit.NSControlStateValueOn, AppKit.NSControlStateValueOff

_targets = []   # keep action targets alive (AppKit holds them weakly)


class Target(NSObject):
    """Wraps a Python callable so it can be a control's target/action."""

    def initWithCallback_(self, callback):
        self = objc.super(Target, self).init()
        if self is None:
            return None
        self.callback = callback
        return self

    def fire_(self, sender):
        self.callback(sender)


def on_action(control, callback):
    target = Target.alloc().initWithCallback_(callback)
    _targets.append(target)
    control.setTarget_(target)
    control.setAction_("fire:")
    return control


class FlippedView(AppKit.NSView):
    """Document view for scroll views: y grows downwards so content starts at the top."""

    def isFlipped(self):
        return True


def no_autoresize(view):
    view.setTranslatesAutoresizingMaskIntoConstraints_(False)
    return view


def pin(view, to, inset=0):
    """Pin all four edges of `view` to `to`."""
    no_autoresize(view)
    AppKit.NSLayoutConstraint.activateConstraints_([
        view.leadingAnchor().constraintEqualToAnchor_constant_(to.leadingAnchor(), inset),
        view.trailingAnchor().constraintEqualToAnchor_constant_(to.trailingAnchor(), -inset),
        view.topAnchor().constraintEqualToAnchor_constant_(to.topAnchor(), inset),
        view.bottomAnchor().constraintEqualToAnchor_constant_(to.bottomAnchor(), -inset),
    ])


def fixed_size(view, w=None, h=None):
    no_autoresize(view)
    cs = []
    if w is not None:
        cs.append(view.widthAnchor().constraintEqualToConstant_(w))
    if h is not None:
        cs.append(view.heightAnchor().constraintEqualToConstant_(h))
    AppKit.NSLayoutConstraint.activateConstraints_(cs)
    return view


def fill_width(views, container, margin=0):
    """Make views as wide as the container, minus `margin` on each side (the stack's insets)."""
    AppKit.NSLayoutConstraint.activateConstraints_(
        [v.widthAnchor().constraintEqualToAnchor_constant_(container.widthAnchor(), -2 * margin)
         for v in views])


def stack(views, orientation=V, spacing=8, align=None, insets=None):
    s = AppKit.NSStackView.stackViewWithViews_([v for v in views if v is not None])
    s.setOrientation_(orientation)
    s.setSpacing_(spacing)
    s.setAlignment_(align if align is not None else
                    (AppKit.NSLayoutAttributeLeading if orientation == V else AppKit.NSLayoutAttributeCenterY))
    if insets:
        s.setEdgeInsets_(insets)        # (top, left, bottom, right)
    return no_autoresize(s)


def symbol(name, size=15, weight=None, scale=None):
    img = AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_(name, None)
    if img is None:
        img = AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_("questionmark.circle", None)
    cfg = AppKit.NSImageSymbolConfiguration.configurationWithPointSize_weight_(
        size, weight if weight is not None else AppKit.NSFontWeightRegular)
    if scale is not None:
        cfg = cfg.configurationByApplyingConfiguration_(
            AppKit.NSImageSymbolConfiguration.configurationWithScale_(scale))
    return img.imageWithSymbolConfiguration_(cfg)


def cg(rgb, alpha=1.0):
    return Quartz.CGColorCreateGenericRGB(rgb[0], rgb[1], rgb[2], alpha)


def icon_tile(symbol_name, rgb, size=28):
    """A coloured rounded square with a white SF Symbol, like System Settings' sidebar icons."""
    tile = fixed_size(AppKit.NSView.alloc().init(), size, size)
    tile.setWantsLayer_(True)
    tile.layer().setCornerRadius_(size * 0.24)
    tile.layer().setBackgroundColor_(cg(rgb))
    iv = AppKit.NSImageView.imageViewWithImage_(symbol(symbol_name, size * 0.5, AppKit.NSFontWeightSemibold))
    iv.setContentTintColor_(AppKit.NSColor.whiteColor())
    tile.addSubview_(no_autoresize(iv))
    AppKit.NSLayoutConstraint.activateConstraints_([
        iv.centerXAnchor().constraintEqualToAnchor_(tile.centerXAnchor()),
        iv.centerYAnchor().constraintEqualToAnchor_(tile.centerYAnchor()),
    ])
    return tile


def label(text, size=13, weight=None, color=None, wrap=False, align=None):
    field = (AppKit.NSTextField.wrappingLabelWithString_(text) if wrap
             else AppKit.NSTextField.labelWithString_(text))
    field.setFont_(AppKit.NSFont.systemFontOfSize_weight_(size, weight if weight is not None
                                                          else AppKit.NSFontWeightRegular))
    if color is not None:
        field.setTextColor_(color)
    if align is not None:
        field.setAlignment_(align)
    field.setSelectable_(False)
    return no_autoresize(field)


def secondary(text, size=11.5, wrap=True):
    return label(text, size, color=AppKit.NSColor.secondaryLabelColor(), wrap=wrap)


def section_title(text):
    t = label(text, 13, AppKit.NSFontWeightSemibold)
    return stack([t], insets=(14, 4, 0, 0))


def switch(on, callback):
    s = no_autoresize(AppKit.NSSwitch.alloc().init())
    s.setControlSize_(AppKit.NSControlSizeSmall)
    s.setState_(ON if on else OFF)
    return on_action(s, callback)


def button(title, callback, primary=False, symbol_name=None):
    b = AppKit.NSButton.buttonWithTitle_target_action_(title, None, None)
    b.setBezelStyle_(AppKit.NSBezelStyleRounded)
    b.setControlSize_(AppKit.NSControlSizeRegular)
    if primary:
        b.setKeyEquivalent_("\r")
    if symbol_name:
        b.setImage_(symbol(symbol_name, 12))
        b.setImagePosition_(AppKit.NSImageLeading)
    return on_action(no_autoresize(b), callback)


def separator():
    box = AppKit.NSBox.alloc().init()
    box.setBoxType_(AppKit.NSBoxSeparator)
    return no_autoresize(box)


def row(left_views, title, subtitle, accessory, min_height=52):
    """[icon] Title / subtitle ............ [accessory]"""
    text = stack([label(title, 13, AppKit.NSFontWeightMedium)] + ([secondary(subtitle)] if subtitle else []),
                 spacing=2)
    text.setHuggingPriority_forOrientation_(1, H)          # take all spare width
    text.setContentCompressionResistancePriority_forOrientation_(250, H)
    views = list(left_views) + [text] + ([accessory] if accessory is not None else [])
    r = stack(views, H, spacing=12, insets=(9, 14, 9, 14))
    r.heightAnchor().constraintGreaterThanOrEqualToConstant_(min_height).setActive_(True)
    return r


def card(rows):
    """Rounded, bordered group of rows separated by hairlines."""
    box = no_autoresize(AppKit.NSBox.alloc().init())
    box.setBoxType_(AppKit.NSBoxCustom)
    box.setTitlePosition_(AppKit.NSNoTitle)
    box.setCornerRadius_(10)
    box.setBorderWidth_(1)
    box.setBorderColor_(AppKit.NSColor.separatorColor())
    box.setFillColor_(AppKit.NSColor.controlBackgroundColor())
    box.setContentViewMargins_((0, 0))

    items = []
    for i, r in enumerate(rows):
        if i:
            items.append(separator())
        items.append(r)
    inner = stack(items, spacing=0)
    box.contentView().addSubview_(inner)
    pin(inner, box.contentView())
    fill_width(items, inner)
    return box


def status_pill(text, rgb):
    """Small coloured status text with a dot, e.g. '● Allowed'."""
    s = label(f"● {text}", 11.5, AppKit.NSFontWeightMedium,
              AppKit.NSColor.colorWithCalibratedRed_green_blue_alpha_(rgb[0], rgb[1], rgb[2], 1.0))
    return s


GREEN, ORANGE, RED, BLUE, PURPLE, GREY, TEAL = (
    (0.20, 0.70, 0.35), (1.00, 0.58, 0.10), (0.95, 0.30, 0.30), (0.10, 0.48, 1.00),
    (0.58, 0.36, 0.92), (0.55, 0.55, 0.60), (0.15, 0.68, 0.75))


def bring_to_front(window):
    """Show `window` on the desktop the user is looking at (even over a full-screen app) and
    bring the app forward. Menu bar apps otherwise open windows on whichever Space they like."""
    window.setCollectionBehavior_(AppKit.NSWindowCollectionBehaviorMoveToActiveSpace
                                  | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary)
    app = AppKit.NSApp
    if app.respondsToSelector_("activate"):      # macOS 14+
        app.activate()
    else:
        app.activateIgnoringOtherApps_(True)
    window.makeKeyAndOrderFront_(None)
    window.orderFrontRegardless()
