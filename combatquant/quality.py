"""Frame-local visibility rules for upright athletes in edited video."""

import numpy as np

# A single adjacent pair supports tracking a cropped arm or leg. No mandatory
# shoulders or pelvis, and no extrapolation from a previous frame.
SEGMENTS = (
    (11, 12),
    (23, 24),
    (11, 13),
    (13, 15),
    (12, 14),
    (14, 16),
    (11, 23),
    (12, 24),
    (23, 25),
    (25, 27),
    (24, 26),
    (26, 28),
)


def _content_bounds(image):
    """Locate active picture on both axes, even across a mid-clip edit."""
    height, width = image.shape[:2]
    # Average over narrow stripes, reducing sensitivity to isolated compression
    # speckles in black bars. The input is the inference frame, not full HD.
    rows = np.flatnonzero(image[:, ::8].mean(axis=(1, 2)) > 5)
    cols = np.flatnonzero(image[::8, :].mean(axis=(0, 2)) > 5)
    if not len(rows) or not len(cols):
        return None
    return (
        cols[0] / width,
        rows[0] / height,
        (cols[-1] + 1) / width,
        (rows[-1] + 1) / height,
    )


def screen(points, small):
    """Return a screened copy or None. No persistent state across frames."""
    if points is None:
        return None
    bounds = _content_bounds(small)
    if bounds is None:
        return None
    left, top, right, bottom = bounds
    out = points.copy()
    x, y, _, visibility = out.T
    inside = (x >= left) & (x < right) & (y >= top) & (y < bottom)
    eligible = inside & np.isfinite(out).all(axis=1)
    out[~eligible, 3] = 0
    valid = eligible & (visibility >= 0.5)

    # Reject inverted torso detections on vertical equipment only when
    # shoulders and hips can both be observed. Ignore inferred hidden joints.
    shoulders = y[11:13][valid[11:13]]
    hips = y[23:25][valid[23:25]]
    if shoulders.size and hips.size and hips.mean() <= shoulders.mean():
        return None

    supported = {j for a, b in SEGMENTS if valid[a] and valid[b] for j in (a, b)}
    if not supported:
        return None
    for j in (*range(11, 17), *range(23, 29)):
        if valid[j] and j not in supported:
            out[j, 3] = 0
    # Do not draw an isolated foot triangle or floating hands/head on a
    # lower-body-only crop. Distal points must have an observed anchor.
    for side in (0, 1):
        if 27 + side not in supported:
            out[[29 + side, 31 + side], 3] = 0
        if 15 + side not in supported:
            out[[17 + side, 19 + side, 21 + side], 3] = 0
    if supported.isdisjoint((11, 12)):
        out[:11, 3] = 0
    return out
