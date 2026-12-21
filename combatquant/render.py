"""Render MediaPipe landmarks on video and a synchronized dark canvas."""

import cv2
import numpy as np

# BGR palette. Left and right always mean the athlete's anatomical sides.
_LEFT = (226, 235, 53)
_RIGHT = (75, 163, 255)
_INK = (29, 21, 12)
_WHITE = (252, 248, 241)
_AA = cv2.LINE_AA
_LIMBS = (
    (11, 13),
    (13, 15),
    (11, 23),
    (23, 25),
    (25, 27),
    (27, 29),
    (29, 31),
    (31, 27),
)
_EDGES = [(11, 12, _WHITE), (23, 24, _WHITE)] + [
    (a + side, b + side, color)
    for side, color in enumerate((_LEFT, _RIGHT))
    for a, b in _LIMBS
]


def _pose(canvas, joints, scale):
    width = max(1, round(5 * scale))
    border = max(1, round(2 * scale))
    radius = max(2, round(7 * scale))
    for a, b, color in _EDGES:
        if a in joints and b in joints:
            cv2.line(canvas, joints[a], joints[b], _INK, width + 2 * border, _AA)
            cv2.line(canvas, joints[a], joints[b], color, width, _AA)
    # Head position is represented by the detected nose, without a guessed neck.
    for index, xy in joints.items():
        color = _WHITE if index == 0 else (_LEFT if index % 2 else _RIGHT)
        cv2.circle(canvas, xy, radius + border, _INK, -1, _AA)
        cv2.circle(canvas, xy, radius, color, -1, _AA)
        cv2.circle(canvas, xy, radius // 2, _WHITE, -1, _AA)


def _labels(canvas, seconds, motion, scale):
    h, w = canvas.shape[:2]
    pad = round(22 * scale)
    font = cv2.FONT_HERSHEY_SIMPLEX
    weight = max(1, round(scale * 2))

    def badge(label, x, y, color=_WHITE):
        size = scale * 0.74
        length = cv2.getTextSize(label, font, size, weight)[0][0] + 2 * pad
        if x is None:
            x = w - pad - length
        cv2.rectangle(canvas, (x, y), (x + length, y + round(56 * scale)), _INK, -1)
        cv2.putText(
            canvas,
            label,
            (x + pad, y + round(36 * scale)),
            font,
            size,
            color,
            weight,
            _AA,
        )
        return x + length

    minutes, cs = divmod(round(seconds * 100), 6000)
    badge("COMBATQUANT", pad, pad, _LEFT)
    badge(f"{minutes:02d}:{cs / 100:05.2f}", None, pad)
    bottom = h - pad - round(56 * scale)
    x = badge("LEFT", pad, bottom, _LEFT)
    badge("RIGHT", x, bottom, _RIGHT)
    value = f"{motion:.2f}" if motion is not None and np.isfinite(motion) else "--"
    badge(f"MOTION  {value} H/s", None, bottom)


def render(frame, points, seconds, motion):
    """Return overlay and skeleton BGR frames. Motion uses image heights/second."""
    h, w = frame.shape[:2]
    scale = min(h, w) / 1080
    overlay = frame.copy()
    skeleton = np.empty_like(frame)
    skeleton[:] = _INK
    joints = {}
    if points is not None:
        for i in (0, *range(11, 17), *range(23, 33)):
            x, y, _, visibility = points[i]
            if visibility >= 0.5 and 0 <= x < 1 and 0 <= y < 1:
                joints[i] = (round(float(x) * (w - 1)), round(float(y) * (h - 1)))
    count = sum(j in joints for j in (*range(11, 17), *range(23, 29)))
    for canvas in (overlay, skeleton):
        _pose(canvas, joints, scale)
        _labels(canvas, seconds, motion, scale)
        if count < 12:
            label = f"PARTIAL  {count}/12" if count else "TRACKING PAUSED"
            location = (round(24 * scale), round(122 * scale))
            font = cv2.FONT_HERSHEY_SIMPLEX
            cv2.putText(
                canvas,
                label,
                location,
                font,
                0.8 * scale,
                _INK,
                max(2, round(5 * scale)),
                _AA,
            )
            cv2.putText(
                canvas,
                label,
                location,
                font,
                0.8 * scale,
                _WHITE,
                max(1, round(2 * scale)),
                _AA,
            )
    return overlay, skeleton
