import unittest

import numpy as np

from combatquant.continuity import Continuity
from combatquant.quality import screen


def pose(x):
    p = np.zeros((33, 4))
    p[[11, 12, 13, 14, 23, 24], 3] = .95
    p[:, 0] = x
    p[11:15, 1] = [.2, .2, .3, .3]
    p[23:25, 1] = .6
    return p


class TestContinuity(unittest.TestCase):
    def setUp(self):
        self.image = np.full((300, 200, 3), 90, np.uint8)
        self.guard = Continuity()
        self.guard.remember(pose(.8), 0)

    def test_jump_is_rejected_then_lock_expires(self):
        bag = pose(.2)
        for t in [.1, .2, .5]:
            self.assertIsNone(self.guard.check(bag, self.image, t))
        self.assertIs(self.guard.check(bag, self.image, 1), bag)

    def test_collapsed_torso_preserves_arms(self):
        p = pose(.81)
        p[23:25, 1] = .25
        q = self.guard.check(p, self.image, .1)
        self.assertTrue((q[11:15, 3] > .5).all())
        self.assertFalse(q[23:, 3].any())

    def test_retry_corrects_crop_coordinates(self):
        self.image[:60] = 0
        q = self.guard.recover(self.image, .1, lambda _: pose(.7))
        self.assertAlmostEqual(q[11, 0], .34 + .66 * .7)
        self.assertAlmostEqual(q[11, 1], .2 + .8 * .2)

    def test_single_shoulder_retry_masks_pelvis(self):
        p = pose(.7)
        p[12, 3] = 0
        q = self.guard.recover(self.image, .1, lambda _: p)
        self.assertFalse(q[23:, 3].any())
        self.assertGreater(q[11, 3], .5)

    def test_no_pose_no_extrapolation(self):
        self.assertIsNone(self.guard.recover(self.image, .1, lambda _: None))
        self.assertIsNone(self.guard.check(None, self.image, .1))

    def test_legs_remain_independent(self):
        p = pose(.2)
        p[:23, 3] = 0
        legs = screen(p, self.image)
        self.assertIs(self.guard.check(legs, self.image, .2), legs)
