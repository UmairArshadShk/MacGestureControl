"""Draws what DeskMate sees and thinks onto the camera preview.

- Body skeleton, green when your posture is good and red when it isn't, with coaching guides:
  a dotted line where your head should be, a level line when you lean, and live meters.
- Face box coloured by focus, face/mouth highlighted on touch, other faces marked when watching.
- Hands, with meeting-gesture progress.
- A side panel with every feature's status, and a big counter during exercise.
"""

import cv2

GREEN, RED, YELLOW = (90, 200, 90), (70, 70, 235), (40, 200, 255)
GREY, WHITE, DARK, BLUE = (170, 170, 170), (255, 255, 255), (25, 25, 25), (235, 170, 60)
LEVEL_COLOR = {"ok": GREEN, "warn": YELLOW, "bad": RED, "idle": GREY}
FONT = cv2.FONT_HERSHEY_SIMPLEX
WIDTH = 1100                      # preview is drawn at this width so text sizes stay consistent
PANEL_W = 300

BODY_LINES = [(11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (11, 23), (12, 24), (23, 24),
              (23, 25), (25, 27), (24, 26), (26, 28), (7, 0), (0, 8)]


def ascii_text(text):
    """OpenCV can only draw plain ASCII."""
    for a, b in (("·", "-"), ("—", "-"), ("…", "..."), ("×", "x"), ("✋", "hand"), ("👍", "thumbs up"),
                 ("▮", "|"), ("→", "->")):
        text = text.replace(a, b)
    return text.encode("ascii", "ignore").decode().strip()


def put(img, text, org, scale=0.55, color=WHITE, thick=1, shadow=True, max_w=None):
    """Draw text with a dark outline (readable on any background), kept inside the image.
    max_w: shorten with '...' to fit this many pixels."""
    text = ascii_text(text)
    width = lambda t: cv2.getTextSize(t, FONT, scale, thick)[0][0]          # noqa: E731
    if max_w is not None and width(text) > max_w:
        while text and width(text + "...") > max_w:
            text = text[:-1]
        text = text.rstrip() + "..."
    x, y = org
    (tw, th), base = cv2.getTextSize(text, FONT, scale, thick)
    x = max(4, min(x, img.shape[1] - tw - 6))
    if shadow:                       # small dark label box: readable on any background
        shade(img, x - 4, y - th - 5, x + tw + 4, y + base + 2, 0.55)
    cv2.putText(img, text, (x, y), FONT, scale, color, thick, cv2.LINE_AA)


def shade(img, x0, y0, x1, y1, alpha=0.6):
    roi = img[max(y0, 0):y1, max(x0, 0):x1]
    if roi.size:
        roi[:] = (roi * (1 - alpha) + DARK[0] * alpha).astype(roi.dtype)


def bar(img, x, y, w, frac, color, h=8):
    cv2.rectangle(img, (x, y), (x + w, y + h), (80, 80, 80), -1)
    cv2.rectangle(img, (x, y), (x + int(w * max(0.0, min(frac, 1.0))), y + h), color, -1)


def dotted_line(img, p0, p1, color, gap=10):
    (x0, y0), (x1, y1) = p0, p1
    n = max(int(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5 // gap), 1)
    for i in range(0, n, 2):
        a = (int(x0 + (x1 - x0) * i / n), int(y0 + (y1 - y0) * i / n))
        b = (int(x0 + (x1 - x0) * (i + 1) / n), int(y0 + (y1 - y0) * (i + 1) / n))
        cv2.line(img, a, b, color, 2, cv2.LINE_AA)


def draw(frame, obs, hub):
    h, w = frame.shape[:2]
    img = cv2.resize(frame, (WIDTH, int(h * WIDTH / w)))
    h, w = img.shape[:2]
    px = lambda p: (int(p[0] * w), int(p[1] * h))          # noqa: E731

    posture, focus = hub.get("posture"), hub.get("focus")
    touch, privacy = hub.get("face_touch"), hub.get("privacy")
    exercise, meeting = hub.get("exercise"), hub.get("meeting")

    # --- Body + posture guides -------------------------------------------------------------------
    body_color = GREY
    if posture and posture.baseline is not None and posture.visible:
        body_color = RED if posture.problems else GREEN
    if obs.body:
        b = obs.body
        for i, j in BODY_LINES:
            if b.seen(i, j):
                cv2.line(img, px(b.p(i)), px(b.p(j)), body_color, 3, cv2.LINE_AA)
        for i in (0, 7, 8, 11, 12, 13, 14, 15, 16):
            if b.seen(i):
                cv2.circle(img, px(b.p(i)), 5, WHITE, -1, cv2.LINE_AA)
        if posture:
            _posture_guides(img, b, posture, px, w)

    # --- Faces ---------------------------------------------------------------------------------------
    for k, f in enumerate(obs.faces):
        (x0, y0), (x1, y1) = px(f.box[:2]), px(f.box[2:])
        if k == 0:
            color = GREEN if (focus and focus.raw == "screen") else YELLOW
            label = {"screen": "looking at screen", "turned": "looking away",
                     "down": "looking down"}.get(focus.raw if focus else "", "")
            if touch and touch.touching:
                color, label = RED, "hand at your " + ("mouth" if touch.zone == "mouth" else "face")
                if touch.zone == "mouth":
                    cv2.circle(img, px(f.mouth), int(0.3 * f.width * w), RED, 2, cv2.LINE_AA)
            cv2.rectangle(img, (x0, y0), (x1, y1), color, 2, cv2.LINE_AA)
            put(img, label + ("  (eyes closed)" if f.blink > 0.5 else ""), (x0, y0 - 8), 0.5, color)
        else:
            watching = abs(f.yaw) < 0.4
            cv2.rectangle(img, (x0, y0), (x1, y1), RED if watching else GREY, 2, cv2.LINE_AA)
            if watching and privacy:
                put(img, "watching your screen", (x0, y0 - 8), 0.5, RED)

    # --- Hands -----------------------------------------------------------------------------------------
    for hand in obs.hands:
        for tip in hand.tips:
            cv2.circle(img, px(tip), 5, BLUE, -1, cv2.LINE_AA)
        cv2.circle(img, px(hand.palm), 8, BLUE, 2, cv2.LINE_AA)
        if meeting and meeting.profile_name and hand.pose in ("open", "thumbs_up"):
            hold = meeting.mute_hold if hand.pose == "open" else meeting.hand_hold
            x, y = px(hand.palm)
            put(img, "mute" if hand.pose == "open" else "raise hand", (x - 30, y + 30), 0.5, BLUE)
            bar(img, x - 30, y + 38, 70, hold.progress(obs.t), BLUE)

    # --- Big centre messages: exercise / leaving --------------------------------------------------
    lock = hub.get("auto_lock")
    if exercise and exercise.active:
        s = exercise.status()
        put(img, s.headline, (PANEL_W + 20, 50), 1.0, LEVEL_COLOR.get(s.level, WHITE), 2)
        if s.details:
            put(img, s.details[0], (PANEL_W + 20, 85), 0.6, WHITE)
    elif lock and lock.absent_since is not None and not lock.locked:
        put(img, lock.status().headline, (PANEL_W + 20, h // 2), 0.9, YELLOW, 2)

    _side_panel(img, hub, h)
    if hub.paused:
        put(img, "PAUSED (press P)", (w - 230, 35), 0.8, YELLOW, 2)
    return img


def _posture_guides(img, b, posture, px, w):
    if posture.baseline is None:
        # Calibration: ask to sit up straight, with progress
        frac = posture.calibration_progress(posture.last_t or 0)
        x, y = PANEL_W + 20, img.shape[0] - 70
        shade(img, x - 10, y - 30, x + 520, y + 28)
        put(img, "Sit up straight: learning your good posture", (x, y), 0.65, WHITE, 2, shadow=False)
        bar(img, x, y + 12, 500, frac, GREEN)
        return
    r = posture.readings()
    if r is None:
        return
    sw = b.shoulder_width
    mid = b.shoulder_mid
    nose = b.p(0)

    # Where your head should be: same height above the shoulders as in your good posture.
    target_y = mid[1] - r["base_head"] * sw
    limit_y = mid[1] - r["base_head"] * (r["head_limit_pct"] / 100) * sw
    x0, x1 = nose[0] - 0.6 * sw, nose[0] + 0.6 * sw
    head_ok = r["head_pct"] >= r["head_limit_pct"]
    dotted_line(img, px((x0, target_y)), px((x1, target_y)), GREEN)
    put(img, "your best head height", (px((x1, target_y))[0] + 6, px((x1, target_y))[1] + 5), 0.45, GREEN)
    if not head_ok:
        dotted_line(img, px((x0, limit_y)), px((x1, limit_y)), YELLOW, gap=6)
        cv2.arrowedLine(img, px(nose), px((nose[0], target_y)), YELLOW, 2, cv2.LINE_AA, tipLength=0.25)

    # Shoulders: show a level reference when leaning
    tilt_ok = abs(r["tilt_off"]) <= r["tilt_limit"]
    if not tilt_ok:
        half = 0.6 * sw
        dotted_line(img, px((mid[0] - half, mid[1])), px((mid[0] + half, mid[1])), YELLOW)

    # Coaching box with meters
    closer = r["closer_pct"]
    close_ok = closer is None or closer <= r["closer_limit_pct"]
    tips = []
    if not head_ok:
        tips.append("Lift your head up to the green line")
    if not close_ok:
        tips.append("Sit back a little")
    if not tilt_ok:
        tips.append("Level your shoulders")
    x, y = PANEL_W + 20, img.shape[0] - 118
    shade(img, x - 10, y - 30, x + 560, y + 100)
    if tips:
        put(img, "Posture: " + "  |  ".join(tips), (x, y), 0.6, RED, 2, shadow=False)
    else:
        put(img, "Posture: good - keep it up", (x, y), 0.6, GREEN, 2, shadow=False)

    def meter(row, label, frac, ok, text):
        yy = y + 25 + row * 24
        put(img, label, (x, yy + 8), 0.48, WHITE, shadow=False)
        bar(img, x + 130, yy, 260, frac, GREEN if ok else RED, h=10)
        put(img, text, (x + 400, yy + 9), 0.45, GREEN if ok else RED, shadow=False)

    meter(0, "Head height", (r["head_pct"] - 60) / 45, head_ok,
          f"{r['head_pct']:.0f}% of best (min {r['head_limit_pct']:.0f}%)")
    meter(1, "Shoulders", 1 - abs(r["tilt_off"]) / (2 * r["tilt_limit"]), tilt_ok,
          f"{abs(r['tilt_off']):.0f} deg off level (max {r['tilt_limit']:.0f})")
    if closer is not None:
        meter(2, "Distance", 1 - max(closer, 0) / (2 * r["closer_limit_pct"]), close_ok,
              f"{max(closer, 0):.0f}% closer (max {r['closer_limit_pct']:.0f}%)")


def _side_panel(img, hub, h):
    shade(img, 0, 0, PANEL_W, h, 0.65)
    put(img, "DeskMate", (14, 30), 0.75, WHITE, 2, shadow=False)
    y = 62
    for feature in hub.features.values():
        s = feature.status()
        put(img, feature.title, (14, y), 0.5, GREY, 1, shadow=False)
        put(img, s.headline, (14, y + 20), 0.52, LEVEL_COLOR.get(s.level, WHITE), 1, shadow=False,
            max_w=PANEL_W - 24)
        y += 50
        if y > h - 40:
            break
    put(img, "Keys (in terminal): C X P V Q", (14, h - 16), 0.45, GREY, 1, shadow=False)
