"""Known backgrounds and foregrounds supplement the unlabelled gallery."""

import unittest
import numpy as np
from layered import grouping, together, prediction, lights, multistop, rgb, cv2


def graph(owner):
    nbr = [set() for _ in range(owner.max() + 1)]
    for x in (owner, owner.T):
        a, b = x[:, :-1], x[:, 1:]
        for i, j in zip(a[a != b], b[a != b]):
            nbr[i].add(j)
            nbr[j].add(i)
    return nbr


def bands(gap, contrast=0):
    owner = np.zeros((80, 120), "i")
    x = 60 - gap // 2
    owner[:, x : x + gap] = 1
    owner[:, x + gap :] = 2
    colors = [[150, 80, 70], [30, 160, 180], [150 + contrast, 80, 70]]
    return owner, grouping(owner, colors, {}, graph(owner))


class Layers(unittest.TestCase):
    def test_occlusion(self):
        for w in [4, 16, 40]:
            owner, (groups, patches) = bands(w)
            self.assertEqual(groups, [[0, 2]])
            self.assertEqual(len(patches), 1)
            a, b, poly, c = patches[0]
            self.assertEqual((a, b, c), (0, 1, 2))
            coverage = np.zeros(owner.shape, "u1")
            cv2.fillPoly(coverage, [np.array(poly, "i").reshape(-1, 2)], 1)
            self.assertTrue((coverage[owner == b] == 1).all())
            # Known ground truth is a full rectangular base of constant RGB.
            pred = np.where(owner == 2, 0, owner)
            pred[(coverage != 0) & (owner == b)] = a
            self.assertFalse(pred.any())

    def test_reject(self):
        for w, delta in [(16, 80), (58, 0)]:
            _, (groups, patches) = bands(w, delta)
            self.assertFalse(groups or patches)

    def test_island(self):
        a = np.zeros((80, 120), "i")
        a[30:50, 40:80] = 1
        colors = [[180] * 3, [30] * 3]
        self.assertEqual(grouping(a, colors, {}, graph(a))[1], [[0, 1, []]])
        a[30:50, :80] = 1
        self.assertFalse(grouping(a, colors, {}, graph(a))[1])

    def test_internal_line(self):
        a = np.zeros((80, 120), "i")
        a[:, 60:] = 1
        colors = [[150] * 3, [151] * 3]
        groups, patches = grouping(a, colors, {(0, 1): 80}, graph(a))
        self.assertEqual(groups, [[0, 1]])
        self.assertFalse(patches)
        obj = {"fill": [["#969696", []], ["#979797", []]]}
        image = np.full((*a.shape, 3), 150, "u1")
        self.assertEqual(together(obj, a, image, groups, {}), groups)

    def test_gradients(self):
        xy = np.mgrid[:61, :61].reshape(2, -1).T.astype(float)
        w = np.ones(len(xy))
        base = ["#828282", []]
        seed = np.broadcast_to(rgb(base[0]), (len(xy), 3))
        ramp = seed + abs(xy[:, :1] - 30)
        multistop(base, xy, ramp, w)
        self.assertGreater(len(base[2]), 6)
        self.assertLess(np.abs(prediction(base, xy) - ramp).mean(), 1)
        t = np.maximum(0, 1 - np.linalg.norm(xy - 30, axis=1) / 22)
        dots = lights(xy, seed + (50 * t * t * (3 - 2 * t))[:, None], w, seed)
        self.assertGreater(len(dots), 0)
        self.assertLess(np.linalg.norm(np.array(dots[0][:2]) - 30), 6)
