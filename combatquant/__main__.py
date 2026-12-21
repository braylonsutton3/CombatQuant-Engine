"""Single-athlete video analysis CLI."""

import argparse
import csv
import json
import tempfile
from contextlib import ExitStack, closing
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np

from .continuity import Continuity
from .media import Encoder, decode, probe
from .quality import screen
from .render import render
from .verify import verify

BODY = [11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28]


def visible(p):
    if p is None:
        return np.zeros(33, bool)
    return (p[:, 3] >= 0.5) & (p[:, :2] >= 0).all(axis=1) & (p[:, :2] < 1).all(axis=1)


def motion(a, b, dt, aspect):
    valid = (visible(a) & visible(b))[BODY]
    if valid.sum() < 4 or dt <= 0:
        return None
    delta = (b[BODY, :2] - a[BODY, :2])[valid] * [aspect, 1]
    return float(np.median(np.linalg.norm(delta, axis=1)) / dt)


def detect(model, image):
    result = model.process(cv2.cvtColor(image, cv2.COLOR_BGR2RGB)).pose_landmarks
    if result is None:
        return None
    return np.array([[p.x, p.y, p.z, p.visibility] for p in result.landmark])


def analyze(source, out):
    stream, w, h, times = probe(source)
    if w % 2 or h % 2:
        raise ValueError("H.264 output requires even dimensions")
    summary = []
    cv2.setNumThreads(1)
    with ExitStack() as stack:
        pose = stack.enter_context(
            mp.solutions.pose.Pose(model_complexity=1, smooth_landmarks=True)
        )
        frames = stack.enter_context(closing(decode(source, stream, w, h)))
        writers = [
            Encoder(stack, out / (name + ".mp4"), width, h, stream)
            for name, width in [("overlay", w), ("skeleton", w), ("comparison", 2 * w)]
        ]
        table = csv.writer(
            stack.enter_context((out / "landmarks.csv").open("w", newline=""))
        )
        table.writerow(
            ["frame", "seconds", "id", "name", "x", "y", "z", "visibility", "usable"]
        )
        tracker = Continuity()
        retry = None
        previous = None
        for i, (pts, frame) in enumerate(zip(times, frames, strict=True)):
            small = cv2.resize(
                frame,
                None,
                fx=min(1, 960 / max(w, h)),
                fy=min(1, 960 / max(w, h)),
                interpolation=cv2.INTER_AREA,
            )
            raw = screen(detect(pose, small), small)
            points = tracker.check(raw, small, pts / 1e6)
            method = "primary"
            if tracker.shoulders is not None and (points is None or points is not raw):
                if retry is None:
                    retry = stack.enter_context(mp.solutions.pose.Pose(
                        static_image_mode=True, min_detection_confidence=0.32
                    ))
                alternative = tracker.recover(small, pts / 1e6, lambda roi: detect(retry, roi))
                if visible(alternative)[BODY].sum() > visible(points)[BODY].sum():
                    points = alternative
                    method = "regional"
            tracker.remember(points, pts / 1e6)
            valid = visible(points)
            speed = motion(previous, points, (pts - times[i - 1]) / 1e6, w / h)
            previous = points
            for j, name in enumerate(mp.solutions.pose.PoseLandmark):
                table.writerow(
                    [
                        i,
                        pts / 1e6,
                        j,
                        name.name,
                        *([None] * 4 if points is None else points[j]),
                        int(valid[j]),
                    ]
                )
            summary.append(
                {
                    "seconds": pts / 1e6,
                    "detected": points is not None,
                    "method": method if points is not None else "paused",
                    "visible_body": int(valid[BODY].sum()),
                    "motion_hps": speed,
                }
            )
            overlay, skeleton = render(frame, points, pts / 1e6, speed)
            for writer, image in zip(
                writers, (overlay, skeleton, np.hstack((frame, overlay)))
            ):
                writer.write(image, pts)
            if i % 50 == 0:
                print(i, len(times), flush=True)
        for writer in writers:
            writer.finish()
    report = {
        "width": w,
        "height": h,
        "frame_count": len(times),
        "detected_frames": sum(row["detected"] for row in summary),
        "timeline": summary,
    }
    (out / "metrics.json").write_text(json.dumps(report, indent=2, allow_nan=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["analyze"])
    parser.add_argument("source", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a new output directory")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        analyze(args.source.resolve(), Path(tmp))
        verify(args.source.resolve(), Path(tmp))
        Path(tmp).rename(args.output)


if __name__ == "__main__":
    main()
