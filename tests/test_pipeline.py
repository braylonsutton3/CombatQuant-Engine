import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

from combatquant.__main__ import analyze, motion, visible
from combatquant.render import render
from combatquant.verify import verify


class Tests(unittest.TestCase):
    def test_speed_in_height_units(self):
        a = np.full((33, 4), 0.5)
        b = a.copy()
        b[:, 0] += 0.1
        self.assertAlmostEqual(motion(a, b, 0.2, 2), 1)
        self.assertIsNone(motion(None, b, 0.2, 2))
        self.assertIsNone(motion(a, b, 0, 2))

    def test_visibility(self):
        a = np.full((33, 4), 0.6)
        a[0, 0] = -1
        a[1, 3] = 0.49
        self.assertEqual(visible(a).sum(), 31)
        self.assertFalse(visible(None).any())

    def test_overlay(self):
        frame = np.zeros((640, 360, 3), np.uint8)
        overlay, skeleton = render(frame, np.full((33, 4), 0.5), 0, None)
        self.assertFalse(frame.any())
        self.assertTrue(overlay[320, 180].any())
        self.assertEqual(skeleton.shape, frame.shape)

    def test_empty_scene(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "blank.mp4"
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=size=640x360:rate=25",
                    "-frames:v",
                    "5",
                    str(source),
                ],
                check=True,
            )
            analyze(source, root)
            verify(source, root)
            data = json.loads((root / "metrics.json").read_text())
            self.assertEqual(data["detected_frames"], 0)
            self.assertEqual(data["frame_count"], 5)


class ScreeningTests(unittest.TestCase):
    def test_inverted_bag_detection_rejected(self):
        from combatquant.quality import screen

        points = np.full((33, 4), 0.8)
        points[23:25, 1] = 0.65
        self.assertIsNone(screen(points, np.full((320, 180, 3), 90, np.uint8)))

    def test_letterbox_excluded(self):
        from combatquant.quality import screen

        scene = np.zeros((320, 180, 3), np.uint8)
        scene[100:220] = 80
        points = np.full((33, 4), 0.5)
        points[23:25, 1] = 0.65
        points[27, 1] = 0.85
        self.assertFalse(visible(screen(points, scene))[27])
