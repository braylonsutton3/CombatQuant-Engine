"""Visibility regressions across cuts, crops and returning limbs."""

import unittest

import numpy as np

from combatquant.quality import screen


class PartialBodyTests(unittest.TestCase):
    def setUp(self):
        self.image = np.full((100, 100, 3), 70, np.uint8)
        self.points = np.zeros((33, 4))
        self.points[[11, 13, 15, 23, 25, 27], 0] = 0.4
        self.points[[11, 13, 15, 23, 25, 27], 1] = [0.2, 0.3, 0.4, 0.5, 0.7, 0.9]
        self.points[[11, 13, 15, 23, 25, 27], 3] = 0.95

    def test_leg_enter_leave_reenter(self):
        for dropped in (False, True, False):
            scene = self.image.copy()
            if dropped:
                scene[60:] = 0
            screened = screen(self.points, scene)
            self.assertTrue((screened[[11, 13, 15], 3] > 0.5).all())
            self.assertEqual((screened[[25, 27], 3] > 0.5).all(), not dropped)

    def test_knee_and_ankle_only(self):
        self.image[:60] = 0
        screened = screen(self.points, self.image)
        self.assertEqual(list(np.flatnonzero(screened[:, 3] >= 0.5)), [25, 27])

    def test_pillarbox_and_boundary(self):
        self.image[:, :20] = 0
        self.image[:, 80:] = 0
        self.points[15, 0] = 0.8
        self.points[27, 0] = 0.19
        screened = screen(self.points, self.image)
        self.assertEqual(list(np.flatnonzero(screened[:, 3] >= 0.5)), [11, 13, 23, 25])

    def test_fragment_rejected(self):
        self.points[:, 3] = 0
        self.points[25, 3] = 0.9
        self.assertIsNone(screen(self.points, self.image))
