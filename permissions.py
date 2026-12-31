"""macOS permissions (Camera, Accessibility) and Open at Login."""

import sys

import AppKit
import AVFoundation
from Foundation import NSURL

import macos

PANES = {
    "camera": "x-apple.systempreferences:com.apple.preference.security?Privacy_Camera",
    "accessibility": "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
}


def camera_status():
    """'granted', 'denied' or 'undetermined'."""
    s = AVFoundation.AVCaptureDevice.authorizationStatusForMediaType_(AVFoundation.AVMediaTypeVideo)
    return {AVFoundation.AVAuthorizationStatusAuthorized: "granted",
            AVFoundation.AVAuthorizationStatusNotDetermined: "undetermined"}.get(s, "denied")


def request_camera(callback):
    """Show the system camera prompt. callback(granted: bool) runs on a background thread."""
    AVFoundation.AVCaptureDevice.requestAccessForMediaType_completionHandler_(
        AVFoundation.AVMediaTypeVideo, lambda granted: callback(bool(granted)))


def accessibility_granted(prompt=False):
    return macos.accessibility_granted(prompt)


def open_pane(kind):
    AppKit.NSWorkspace.sharedWorkspace().openURL_(NSURL.URLWithString_(PANES[kind]))


def camera_names():
    """Camera names in the same order OpenCV numbers them."""
    devices = AVFoundation.AVCaptureDevice.devicesWithMediaType_(AVFoundation.AVMediaTypeVideo)
    return [d.localizedName() for d in devices] or ["Default camera"]


# --- Open at Login (needs the packaged .app; macOS 13+) ---------------------------------------

def login_item_supported():
    return bool(getattr(sys, "frozen", False))


def login_item_enabled():
    if not login_item_supported():
        return False
    import ServiceManagement
    service = ServiceManagement.SMAppService.mainAppService()
    return service.status() == ServiceManagement.SMAppServiceStatusEnabled


def set_login_item(enabled):
    """Returns (ok, error message or None)."""
    if not login_item_supported():
        return False, "Open at Login works in the installed app, not when running from source."
    import ServiceManagement
    service = ServiceManagement.SMAppService.mainAppService()
    ok, error = (service.registerAndReturnError_(None) if enabled
                 else service.unregisterAndReturnError_(None))
    return bool(ok), (str(error.localizedDescription()) if error is not None else None)
