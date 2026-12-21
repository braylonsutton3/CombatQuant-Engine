"""Independent contract checks for one CombatQuant export. Requires FFmpeg."""

import argparse
import csv
import itertools
import json
import math
import subprocess
from fractions import Fraction
from pathlib import Path
from statistics import median


def probe(path, *, mobile=False):
    # Decoding honors MOV edit lists. Packet counts can include hidden preroll.
    data = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                (
                    "stream=codec_name,codec_tag_string,pix_fmt,width,height,duration,level,avg_frame_rate:stream_side_data=rotation:"
                    "frame=best_effort_timestamp_time"
                ),
                "-of",
                "json",
                str(path),
            ]
        )
    )
    stream = data["streams"][0]
    if mobile:
        if (stream["codec_name"], stream["codec_tag_string"], stream["pix_fmt"]) != (
            "h264",
            "avc1",
            "yuv420p",
        ):
            raise ValueError(f"{path}: expected H.264 AVC, YUV 4:2:0")
        if Fraction(stream["avg_frame_rate"]) <= 30 and stream["level"] > 41:
            raise ValueError(f"{path}: unexpected AVC level")
        with path.open("rb") as handle:
            prefix = handle.read(1024 * 1024)
        if b"moov" not in prefix or (
            b"mdat" in prefix and prefix.index(b"mdat") < prefix.index(b"moov")
        ):
            raise ValueError(f"{path}: missing MP4 fast start")
    size = (stream["width"], stream["height"])
    for side in stream.get("side_data_list", []):
        if abs(side.get("rotation", 0)) % 180 == 90:
            size = size[::-1]
    pts = [float(frame["best_effort_timestamp_time"]) for frame in data["frames"]]
    if not pts or any(b <= a for a, b in itertools.pairwise(pts)):
        raise ValueError(f"{path}: missing or non-increasing presentation times")
    return size, [t - pts[0] for t in pts], float(stream["duration"])


def reject_constant(value):
    raise ValueError(f"Nonstandard JSON numeric value {value}")


def verify_landmarks(path, reference, metrics):
    """Cross-check every landmark against frame timing and visibility counts."""
    detected = 0
    with path.open(newline="", encoding="utf-8") as handle:
        rows = csv.reader(handle)
        if next(rows, []) != [
            "frame",
            "seconds",
            "id",
            "name",
            "x",
            "y",
            "z",
            "visibility",
            "usable",
        ]:
            raise ValueError("Invalid CSV header")
        for index, (t, summary) in enumerate(
            zip(reference, metrics["timeline"], strict=True)
        ):
            body = 0
            for joint in range(33):
                frame, seconds, j, name, *values, flag = next(rows, [])
                if (
                    (int(frame), int(j)) != (index, joint)
                    or not math.isclose(float(seconds), t, abs_tol=0.000002)
                    or not name
                ):
                    raise ValueError(
                        f"CSV alignment error at frame {index}, joint {joint}"
                    )
                if summary["detected"]:
                    x, y, z, v = map(float, values)
                    if not all(map(math.isfinite, (x, y, z, v))) or not 0 <= v <= 1:
                        raise ValueError(f"Invalid pose values at frame {index}")
                    usable = 0 <= x < 1 and 0 <= y < 1 and v >= 0.5
                else:
                    if values != [""] * 4:
                        raise ValueError(
                            f"Missing pose has measurements at frame {index}"
                        )
                    usable = False
                if flag != str(int(usable)):
                    raise ValueError(
                        f"Inconsistent visibility at frame {index}, joint {joint}"
                    )
                if 11 <= joint <= 16 or 23 <= joint <= 28:
                    body += usable
            if body != summary["visible_body"]:
                raise ValueError(f"Body count mismatch at frame {index}")
            detected += int(summary["detected"])
        if next(rows, None) is not None or detected != metrics["detected_frames"]:
            raise ValueError("Unexpected records or detection count mismatch")
    return len(reference) * 33


def verify(source, directory):
    (width, height), reference, duration = probe(source)
    count = len(reference)
    interval = (
        median(b - a for a, b in itertools.pairwise(reference))
        if count > 1
        else duration
    )
    print(f"Source: {width}x{height}, {count} frames, {duration:.6f}s", flush=True)
    for name, factor in (("overlay", 1), ("skeleton", 1), ("comparison", 2)):
        video = directory / f"{name}.mp4"
        size, pts, seconds = probe(video, mobile=True)
        dims = (width * factor, height)
        scale = min(1, (1280 if factor == 1 else 1080) / max(dims))
        expected = tuple(max(2, 2 * round(edge * scale / 2)) for edge in dims)
        if size != expected or len(pts) != count:
            raise ValueError(f"{video}: unexpected {size}, {len(pts)} frames")
        drift = max(abs(a - b) for a, b in zip(reference, pts))
        if max(drift, abs(seconds - duration)) > interval + 0.001:
            raise ValueError(f"{video}: timing differs by over one frame")
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                "-i",
                str(video),
                "-enc_time_base",
                "1:1000000",
                "-vsync",
                "0",
                "-map",
                "0:v:0",
                "-f",
                "null",
                "-",
            ],
            check=True,
        )
        print(
            f"{name}: {size}, {seconds:.6f}s, max timestamp error {drift * 1000:.3f} ms",
            flush=True,
        )

    metrics = json.loads(
        (directory / "metrics.json").read_text(encoding="utf-8"),
        parse_constant=reject_constant,
    )
    if not isinstance(metrics, dict) or not metrics:
        raise ValueError("Missing metrics object")
    if metrics.get("frame_count") != count or len(metrics.get("timeline", [])) != count:
        raise ValueError("Incorrect metrics frame count")
    for t, row in zip(reference, metrics["timeline"], strict=True):
        if abs(t - row["seconds"]) > 0.000002 or not 0 <= row["visible_body"] <= 12:
            raise ValueError("Invalid timeline")
    total = verify_landmarks(directory / "landmarks.csv", reference, metrics)
    print(f"PASS: decoded three videos, {total} landmark records, metrics JSON parsed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    verify(args.source, args.directory)
