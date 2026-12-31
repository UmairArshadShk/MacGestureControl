# PyInstaller build recipe for "Gesture Control.app". Build with ./build_app.sh
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

APP_NAME = "Gesture Control"
VERSION = "1.0.0"

datas = [
    ("models/hand_landmarker.task", "models"),
    ("resources/AppIcon.icns", "resources"),
]
datas += collect_data_files("mediapipe")
binaries = collect_dynamic_libs("mediapipe")

a = Analysis(
    ["gesture_app.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=["AVFoundation", "HIServices", "ServiceManagement", "Quartz", "AppKit",
                   "Foundation", "PyObjCTools.AppHelper"],
    excludes=["tkinter", "IPython", "pytest", "PyInstaller"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name=APP_NAME,
    console=False,
    argv_emulation=False,
    target_arch="arm64",
)
coll = COLLECT(exe, a.binaries, a.datas, name=APP_NAME)
app = BUNDLE(
    coll,
    name=f"{APP_NAME}.app",
    icon="resources/AppIcon.icns",
    bundle_identifier="dev.gesturecontrol.GestureControl",
    version=VERSION,
    info_plist={
        "CFBundleName": APP_NAME,
        "CFBundleDisplayName": APP_NAME,
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": "1",
        "LSUIElement": True,                       # menu bar app: no Dock icon until a window opens
        "LSMinimumSystemVersion": "13.0",
        "LSApplicationCategoryType": "public.app-category.utilities",
        "NSHighResolutionCapable": True,
        "NSCameraUsageDescription": (
            "Gesture Control uses the camera to recognise your hand gestures. "
            "Video is processed on your Mac and is never stored or sent anywhere."),
        "NSHumanReadableCopyright": "Gesture Control",
    },
)
