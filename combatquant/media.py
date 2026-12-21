"""Decode in display orientation and preserve presentation times through encoding."""

import itertools
import json
import subprocess as sp
from fractions import Fraction

import av
import cv2
import numpy as np

CLOCK = Fraction(1, 1000000)


def probe(source):
    data = json.loads(
        sp.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height,color_transfer,r_frame_rate,duration:stream_side_data=rotation:frame=best_effort_timestamp_time",
                "-of",
                "json",
                str(source),
            ]
        )
    )
    stream = data["streams"][0]
    w, h = stream["width"], stream["height"]
    if any(s.get("rotation", 0) % 180 for s in stream.get("side_data_list", [])):
        w, h = h, w
    times = [
        round(float(f["best_effort_timestamp_time"]) * 1000000) for f in data["frames"]
    ]
    if not times or any(a >= b for a, b in itertools.pairwise(times)):
        raise ValueError("Expected strictly increasing video timestamps")
    return stream, w, h, [t - times[0] for t in times]


def decode(source, stream, w, h):
    vf = "format=bgr24"
    if stream.get("color_transfer") in ("arib-std-b67", "smpte2084"):
        vf = "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=mobius:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p,format=bgr24"
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-threads",
        "3",
        "-filter_threads",
        "2",
        "-i",
        str(source),
        "-map",
        "0:v:0",
        "-vf",
        vf,
        "-enc_time_base",
        "1:1000000",
        "-fps_mode", "passthrough",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    with sp.Popen(cmd, stdout=sp.PIPE) as proc:
        try:
            while buf := proc.stdout.read(w * h * 3):
                yield np.frombuffer(buf, np.uint8).reshape(h, w, 3)
            if proc.wait():
                raise RuntimeError("Video decoding failed")
        finally:
            if proc.poll() is None:
                proc.kill()


def output_size(w, h, comparison=False):
    """Fit the entire composed view within a mobile frame, rounded to even pixels."""
    cap = 1080 if comparison else 1280
    scale = min(1, cap / max(w, h))
    return tuple(max(2, 2 * round(edge * scale / 2)) for edge in (w, h))


class Encoder:
    def __init__(self, stack, path, w, h, stream):
        self.file = stack.enter_context(
            av.open(str(path), "w", options={"movflags": "+faststart"})
        )
        self.track = self.file.add_stream(
            "libx264", rate=Fraction(stream["r_frame_rate"]) or 30
        )
        self.size = output_size(w, h, comparison=path.stem == "comparison")
        self.track.width, self.track.height = self.size
        self.track.pix_fmt = "yuv420p"
        self.track.codec_context.time_base = CLOCK
        self.track.options = {
            "crf": "21",
            "x264-params": "8x8dct=0:vbv-maxrate=6000:vbv-bufsize=12000",
            "preset": "veryfast",
            "threads": "2",
            "bf": "0",
        }

    def write(self, image, pts):
        if image.shape[1::-1] != self.size:
            image = cv2.resize(image, self.size, interpolation=cv2.INTER_AREA)
        frame = av.VideoFrame.from_ndarray(image, format="bgr24")
        frame.pts = pts
        frame.time_base = CLOCK
        self.file.mux(self.track.encode(frame))

    def finish(self):
        self.file.mux(self.track.encode())
