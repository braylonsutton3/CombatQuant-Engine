"""Short-lived subject continuity checks for a single upright athlete."""

import numpy as np

from .quality import _content_bounds, screen


def center(points, start):
    pair = points[start:start + 2]
    seen = pair[pair[:, 3] >= 0.5]
    return seen[:, :2].mean(axis=0) if len(seen) else None


class Continuity:
    """Use history to reject jumps, never to draw missing keypoints."""

    def __init__(self):
        self.shoulders = None
        self.last_seen = -1.0
        self.height = None

    def check(self, points, image, seconds):
        if seconds - self.last_seen > 0.8:
            self.shoulders = self.height = None
        if points is None:
            return None
        shoulders = center(points, 11)
        if shoulders is None:
            return points
        hips = center(points, 23)
        if self.shoulders is not None:
            if np.linalg.norm(shoulders - self.shoulders) > 0.35:
                return None
            if hips is not None and self.height is not None:
                if hips[1] - shoulders[1] < 0.55 * self.height:
                    upper = points.copy()
                    upper[23:, 3] = 0
                    return screen(upper, image)
        return points

    def remember(self, points, seconds):
        if points is None:
            return
        shoulders = center(points, 11)
        if shoulders is None:
            return
        self.last_seen = seconds
        self.shoulders = shoulders
        hips = center(points, 23)
        if hips is not None:
            height = hips[1] - shoulders[1]
            self.height = height if self.height is None else 0.8 * self.height + 0.2 * height

    def recover(self, image, seconds, detector):
        """Retry near the athlete with a fresh detection."""
        if self.shoulders is None:
            return None
        bounds = _content_bounds(image)
        if bounds is None:
            return None
        h, w = image.shape[:2]
        left, top, right, bottom = bounds
        x = self.shoulders[0]
        x0, x1 = round(max(left, x - 0.46) * w), round(min(right, x + 0.46) * w)
        y0, y1 = round(top * h), round(bottom * h)
        if min(x1 - x0, y1 - y0) < 64:
            return None
        crop = image[y0:y1, x0:x1]
        candidate = screen(detector(crop), crop)
        if candidate is None or center(candidate, 11) is None:
            return None
        # With one shoulder at the edge, inferred hips may land on equipment.
        if np.count_nonzero(candidate[11:13, 3] >= 0.5) < 2:
            candidate[23:, 3] = 0
            candidate = screen(candidate, crop)
            if candidate is None or center(candidate, 11) is None:
                return None
        candidate[:, 0] = (candidate[:, 0] * (x1 - x0) + x0) / w
        candidate[:, 1] = (candidate[:, 1] * (y1 - y0) + y0) / h
        candidate[:, 2] *= (x1 - x0) / w
        if np.linalg.norm(center(candidate, 11) - self.shoulders) > 0.22:
            return None
        return self.check(candidate, image, seconds)
