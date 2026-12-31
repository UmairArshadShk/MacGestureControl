"""Draw the app icon (1024 px) with AppKit and build resources/AppIcon.icns.

Run: .venv/bin/python tools/make_icon.py
"""

import subprocess
import sys
import tempfile
from pathlib import Path

import AppKit

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "resources"
SIZE = 1024


def draw_icon(path):
    rep = AppKit.NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
        None, SIZE, SIZE, 8, 4, True, False, AppKit.NSDeviceRGBColorSpace, 0, 0)
    ctx = AppKit.NSGraphicsContext.graphicsContextWithBitmapImageRep_(rep)
    AppKit.NSGraphicsContext.saveGraphicsState()
    AppKit.NSGraphicsContext.setCurrentContext_(ctx)

    # macOS icon grid: 824 px rounded square centred in 1024, with a soft drop shadow.
    body = AppKit.NSMakeRect(100, 100, 824, 824)
    shape = AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(body, 185, 185)
    shadow = AppKit.NSShadow.alloc().init()
    shadow.setShadowColor_(AppKit.NSColor.colorWithWhite_alpha_(0, 0.35))
    shadow.setShadowBlurRadius_(28)
    shadow.setShadowOffset_((0, -12))
    AppKit.NSGraphicsContext.saveGraphicsState()
    shadow.set()
    AppKit.NSColor.blackColor().set()
    shape.fill()
    AppKit.NSGraphicsContext.restoreGraphicsState()

    top = AppKit.NSColor.colorWithCalibratedRed_green_blue_alpha_(0.33, 0.55, 1.00, 1)
    bottom = AppKit.NSColor.colorWithCalibratedRed_green_blue_alpha_(0.45, 0.25, 0.95, 1)
    AppKit.NSGradient.alloc().initWithStartingColor_endingColor_(bottom, top).drawInBezierPath_angle_(shape, 70)

    # Soft highlight on the top half
    AppKit.NSGraphicsContext.saveGraphicsState()
    shape.addClip()
    gloss = AppKit.NSBezierPath.bezierPathWithOvalInRect_(AppKit.NSMakeRect(-150, 560, 1324, 700))
    AppKit.NSColor.colorWithWhite_alpha_(1, 0.06).set()
    gloss.fill()
    AppKit.NSGraphicsContext.restoreGraphicsState()

    # The hand
    name = "hand.raised.fingers.spread.fill"
    img = AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_(name, None) or \
        AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_("hand.raised.fill", None)
    cfg = AppKit.NSImageSymbolConfiguration.configurationWithPointSize_weight_(430, AppKit.NSFontWeightMedium)
    cfg = cfg.configurationByApplyingConfiguration_(
        AppKit.NSImageSymbolConfiguration.configurationWithPaletteColors_([AppKit.NSColor.whiteColor()]))
    img = img.imageWithSymbolConfiguration_(cfg)
    w, h = img.size().width, img.size().height
    hand_rect = AppKit.NSMakeRect((SIZE - w) / 2 + 10, (SIZE - h) / 2 - 20, w, h)
    AppKit.NSGraphicsContext.saveGraphicsState()
    hs = AppKit.NSShadow.alloc().init()
    hs.setShadowColor_(AppKit.NSColor.colorWithWhite_alpha_(0, 0.25))
    hs.setShadowBlurRadius_(18)
    hs.setShadowOffset_((0, -8))
    hs.set()
    img.drawInRect_(hand_rect)
    AppKit.NSGraphicsContext.restoreGraphicsState()

    # Motion arcs to the left of the hand ("waving")
    AppKit.NSColor.colorWithWhite_alpha_(1, 0.85).set()
    for i, (radius, alpha) in enumerate(((250, 0.85), (320, 0.55))):
        arc = AppKit.NSBezierPath.bezierPath()
        arc.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_(
            (512 - 10, 470), radius, 150, 205, False)
        arc.setLineWidth_(30 - i * 6)
        arc.setLineCapStyle_(AppKit.NSLineCapStyleRound)
        AppKit.NSColor.colorWithWhite_alpha_(1, alpha).set()
        arc.stroke()

    AppKit.NSGraphicsContext.restoreGraphicsState()
    png = rep.representationUsingType_properties_(AppKit.NSBitmapImageFileTypePNG, {})
    png.writeToFile_atomically_(str(path), True)


def main():
    OUT.mkdir(exist_ok=True)
    master = OUT / "AppIcon-1024.png"
    draw_icon(master)
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "AppIcon.iconset"
        iconset.mkdir()
        for size in (16, 32, 128, 256, 512):
            for scale in (1, 2):
                px = size * scale
                name = f"icon_{size}x{size}{'@2x' if scale == 2 else ''}.png"
                subprocess.run(["sips", "-z", str(px), str(px), str(master), "--out", str(iconset / name)],
                               check=True, capture_output=True)
        subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(OUT / "AppIcon.icns")], check=True)
    print(f"Wrote {master} and {OUT / 'AppIcon.icns'}")


if __name__ == "__main__":
    sys.exit(main())
