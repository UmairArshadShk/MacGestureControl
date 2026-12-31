"""3. Face-touch / nail-biting tracker: counts how often a hand goes to your face or mouth.

A fingertip inside the face area for `hold_s` counts as one touch; near the mouth it's counted
as a mouth touch (nail biting). The camera sees 2D, so a hand held *in front of* the face counts too.
"""

import math

from ..core import Event, Hold
from . import Feature, Status


def touch_zone(face, hands):
    """'mouth', 'face' or None."""
    if face is None:
        return None
    x0, y0, x1, y1 = face.box
    pad = 0.05 * face.width
    zone = None
    for hand in hands:
        for tip in hand.tips:
            if math.dist(tip, face.mouth) < 0.3 * face.width:
                return "mouth"
            if x0 - pad <= tip[0] <= x1 + pad and y0 - pad <= tip[1] <= y1 + pad:
                zone = "face"
    return zone


class FaceTouch(Feature):
    name, title = "face_touch", "Face touching"

    def __init__(self, cfg, stats):
        super().__init__(cfg, stats)
        self.hold = Hold(self.cfg["hold_s"], grace=0.3)
        self.zone = None
        self.touching = False

    def update(self, obs):
        zone = touch_zone(obs.face, obs.hands)
        if zone:
            self.zone = zone if zone == "mouth" or self.zone != "mouth" or not self.touching else self.zone
        self.touching = zone is not None
        if self.hold.update(self.touching, obs.t):
            where = self.zone or "face"
            self.stats.inc(f"face_touch.{where}")
            action = ("sound",) if self.cfg.get("alert", True) else ()
            msg = "Hand at your mouth (nail biting?)" if where == "mouth" else "Touching your face"
            return [Event(self.name, msg, "nudge" if action else "info", action)]
        if not self.touching:
            self.zone = None
        return []

    def status(self):
        face, mouth = self.stats.get("face_touch.face"), self.stats.get("face_touch.mouth")
        line = f"Today: {face + mouth} touches ({mouth} at the mouth)"
        if self.touching:
            return Status("Hand at your " + ("mouth" if self.zone == "mouth" else "face"), "bad", [line])
        return Status("Hands away", "ok", [line])
