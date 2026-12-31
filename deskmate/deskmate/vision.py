"""Camera + MediaPipe (face, hands, body) -> Observation.

The three models run on the same frame. The body model is the heaviest and changes slowly, so by
default it runs every few frames (every frame while an exercise is in progress).
"""

import math
import os
import sys
import time
import urllib.request
from pathlib import Path

os.environ.setdefault("OPENCV_AVFOUNDATION_SKIP_AUTH", "1")   # let the OS prompt, not OpenCV's thread
import cv2  # noqa: E402
import mediapipe as mp  # noqa: E402
from mediapipe.tasks.python import BaseOptions, vision  # noqa: E402

from .observation import Body, Face, Hand, Observation  # noqa: E402

MODELS_DIR = Path.home() / ".deskmate" / "models"
MODEL_URLS = {
    "face": "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task",
    "hand": "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task",
    "pose": "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task",
}

# Face mesh landmark indices
FACE_NOSE, FACE_CHIN = 1, 152
FACE_EYE_A, FACE_EYE_B = 33, 263          # outer eye corners
FACE_CHEEK_A, FACE_CHEEK_B = 234, 454     # face sides
FACE_LIP_TOP, FACE_LIP_BOTTOM = 13, 14


def ensure_models(models_dir=MODELS_DIR, log=print):
    models_dir = Path(models_dir)
    models_dir.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, url in MODEL_URLS.items():
        path = models_dir / f"{name}.task"
        if not path.exists():
            log(f"Downloading the {name} model (first run only)...")
            tmp = path.with_suffix(".part")
            urllib.request.urlretrieve(url, tmp)
            tmp.replace(path)
        paths[name] = str(path)
    return paths


# --- Turning landmarks into signals (pure functions, tested) -----------------------------------

def face_from_landmarks(lm, blendshapes=None):
    """lm: 478 (x, y) face-mesh points. blendshapes: {name: score} or None."""
    xs, ys = [p[0] for p in lm], [p[1] for p in lm]
    box = (min(xs), min(ys), max(xs), max(ys))
    nose, chin = lm[FACE_NOSE], lm[FACE_CHIN]
    a, b = sorted((lm[FACE_CHEEK_A], lm[FACE_CHEEK_B]))
    span = (b[0] - a[0]) or 1e-6
    yaw = ((nose[0] - a[0]) / span - 0.5) * 2
    ea, eb = sorted((lm[FACE_EYE_A], lm[FACE_EYE_B]))
    eye_mid = ((ea[0] + eb[0]) / 2, (ea[1] + eb[1]) / 2)
    pitch = (nose[1] - eye_mid[1]) / ((chin[1] - eye_mid[1]) or 1e-6)
    roll = math.degrees(math.atan2(eb[1] - ea[1], eb[0] - ea[0]))
    top, bottom = lm[FACE_LIP_TOP], lm[FACE_LIP_BOTTOM]
    mouth = ((top[0] + bottom[0]) / 2, (top[1] + bottom[1]) / 2)
    blink = 0.0
    if blendshapes:
        blink = (blendshapes.get("eyeBlinkLeft", 0.0) + blendshapes.get("eyeBlinkRight", 0.0)) / 2
    return Face(box=box, mouth=mouth, yaw=max(-1.0, min(1.0, yaw)), pitch=pitch, roll=roll, blink=blink)


TIPS, PIPS = (8, 12, 16, 20), (6, 10, 14, 18)


def hand_pose(lm):
    """open | thumbs_up | point | fist | other, from 21 hand points."""
    w = lm[0]
    size = math.dist(w, lm[9]) or 1e-6
    straight = [math.dist(w, lm[t]) > 1.15 * math.dist(w, lm[p]) for t, p in zip(TIPS, PIPS)]
    if all(straight):
        cx = sum(lm[i][0] for i in (4, 8, 12, 16, 20)) / 5
        cy = sum(lm[i][1] for i in (4, 8, 12, 16, 20)) / 5
        spread = sum(math.dist(lm[i], (cx, cy)) for i in (4, 8, 12, 16, 20)) / 5 / size
        return "open" if spread >= 0.45 else "other"
    if straight[0] and not any(straight[1:]):
        return "point"
    if not any(straight):
        raise_ = (lm[2][1] - lm[4][1]) / size
        if raise_ > 0.45 and lm[4][1] < min(lm[i][1] for i in PIPS):
            return "thumbs_up"
        return "fist"
    return "other"


def hand_from_landmarks(lm):
    palm_idx = (0, 5, 9, 13, 17)
    palm = (sum(lm[i][0] for i in palm_idx) / 5, sum(lm[i][1] for i in palm_idx) / 5)
    return Hand(tips=[lm[i] for i in (4, 8, 12, 16, 20)], palm=palm, pose=hand_pose(lm),
                size=math.dist(lm[0], lm[9]))


# --- Camera + models -------------------------------------------------------------------------------

class Vision:
    def __init__(self, camera_index=0, max_faces=3, pose_every=3, models_dir=MODELS_DIR, log=print):
        self.camera_index = camera_index
        self.max_faces = max_faces
        self.pose_every = pose_every          # run the body model every N frames (1 = every frame)
        self.models_dir = models_dir
        self.log = log
        self.cap = None
        self._start = time.monotonic()
        self._last_ts = -1
        self._frame_no = 0
        self._last_body = None

    def open(self):
        paths = ensure_models(self.models_dir, self.log)
        video = vision.RunningMode.VIDEO
        self.face_model = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=paths["face"]), running_mode=video,
            num_faces=self.max_faces, output_face_blendshapes=True))
        self.hand_model = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=paths["hand"]), running_mode=video, num_hands=2,
            min_hand_detection_confidence=0.6))
        self.pose_model = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=paths["pose"]), running_mode=video))
        backend = {"darwin": cv2.CAP_AVFOUNDATION, "win32": cv2.CAP_DSHOW}.get(sys.platform, cv2.CAP_ANY)
        self.cap = cv2.VideoCapture(self.camera_index, backend)
        if not self.cap.isOpened():
            raise RuntimeError("Could not open the camera. Check camera permission for your terminal "
                               "(macOS: System Settings > Privacy & Security > Camera).")
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 960)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 540)

    def read(self):
        """Grab one frame and analyse it. Returns (Observation, mirrored BGR frame or None)."""
        t = time.monotonic()
        ok, frame = self.cap.read()
        if not ok:
            return Observation(t=t, camera_ok=False), None
        frame = cv2.flip(frame, 1)
        ts = max(int((t - self._start) * 1000), self._last_ts + 1)
        self._last_ts = ts
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))

        faces = []
        fr = self.face_model.detect_for_video(image, ts)
        for i, lms in enumerate(fr.face_landmarks):
            shapes = ({c.category_name: c.score for c in fr.face_blendshapes[i]}
                      if fr.face_blendshapes else None)
            faces.append(face_from_landmarks([(p.x, p.y) for p in lms], shapes))
        faces.sort(key=lambda f: f.width, reverse=True)

        hr = self.hand_model.detect_for_video(image, ts)
        hands = [hand_from_landmarks([(p.x, p.y) for p in lms]) for lms in hr.hand_landmarks]

        if self._frame_no % max(1, self.pose_every) == 0:
            pr = self.pose_model.detect_for_video(image, ts)
            self._last_body = None
            if pr.pose_landmarks:
                lms = pr.pose_landmarks[0]
                world = pr.pose_world_landmarks[0] if pr.pose_world_landmarks else None
                self._last_body = Body(points=[(p.x, p.y) for p in lms],
                                       world=[(p.x, p.y, p.z) for p in world] if world else None,
                                       visible=[p.visibility if p.visibility is not None else 1.0 for p in lms])
        self._frame_no += 1
        return Observation(t=t, faces=faces, hands=hands, body=self._last_body), frame

    def close(self):
        if self.cap is not None:
            self.cap.release()
        for name in ("face_model", "hand_model", "pose_model"):
            model = getattr(self, name, None)
            if model is not None:
                model.close()
