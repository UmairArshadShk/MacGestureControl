"""What the camera saw in one frame, already turned into simple signals.

Features only read these dataclasses, never raw MediaPipe output, so they can be tested with
hand-made observations. All 2D coordinates are normalized (0..1) in a mirrored image: x grows to
the user's right, y grows downwards.
"""

from dataclasses import dataclass, field
import math


@dataclass
class Face:
    box: tuple                 # (x0, y0, x1, y1) around the face
    mouth: tuple               # (x, y) centre of the lips
    yaw: float = 0.0           # head turn: 0 = facing the screen, ±1 = fully sideways
    pitch: float = 0.0         # nose height between eyes and chin (higher = looking down); compare to a baseline
    roll: float = 0.0          # head tilt in degrees (ear towards shoulder), + = right ear down
    blink: float = 0.0         # 0 = eyes open, 1 = eyes closed

    @property
    def width(self):
        return self.box[2] - self.box[0]

    @property
    def center(self):
        return ((self.box[0] + self.box[2]) / 2, (self.box[1] + self.box[3]) / 2)


@dataclass
class Hand:
    tips: list                 # 5 fingertips (thumb..pinky), (x, y)
    palm: tuple                # (x, y) centre of the palm
    pose: str = "other"        # open | thumbs_up | point | fist | other
    size: float = 0.1          # wrist to middle knuckle, for scale


# MediaPipe pose landmark indices used by the features
NOSE, L_EAR, R_EAR = 0, 7, 8
L_SHOULDER, R_SHOULDER, L_WRIST, R_WRIST = 11, 12, 15, 16
L_HIP, R_HIP, L_KNEE, R_KNEE, L_ANKLE, R_ANKLE = 23, 24, 25, 26, 27, 28


@dataclass
class Body:
    points: list               # 33 (x, y) image points
    world: list = None         # 33 (x, y, z) in metres (for joint angles)
    visible: list = None       # 33 visibility scores 0..1

    def seen(self, *idx, min_vis=0.5):
        return self.visible is None or all(self.visible[i] >= min_vis for i in idx)

    def p(self, i):
        return self.points[i]

    @property
    def shoulder_width(self):
        return math.dist(self.points[L_SHOULDER], self.points[R_SHOULDER]) or 1e-6

    @property
    def shoulder_mid(self):
        a, b = self.points[L_SHOULDER], self.points[R_SHOULDER]
        return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


@dataclass
class Observation:
    t: float                               # seconds (monotonic)
    camera_ok: bool = True
    faces: list = field(default_factory=list)   # largest (closest) face first
    hands: list = field(default_factory=list)
    body: Body = None

    @property
    def face(self):
        return self.faces[0] if self.faces else None

    @property
    def present(self):
        """Someone is in front of the camera."""
        return bool(self.faces) or self.body is not None
