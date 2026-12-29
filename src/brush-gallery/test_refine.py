"""Known T and X connectivity, negative controls and synthetic soft paints."""

import unittest
import numpy as np
from compress import b6
from junctions import reconnect, profiles
from soft_fit import feather, over, optimize


def code(paths):
    return "!!B6A\t960\t4\t32\t26\n**W\t**O\t**G\n" + "".join(
        "p\t" + b6.geometry(np.array(p) * 4, 26) + "\n" for p in paths
    )


class Topology(unittest.TestCase):
    left = [[0, 20], [10, 20], [18, 20], [20, 20], [20, 22], [20, 30], [20, 40]]
    right = [[20, 0], [20, 10], [20, 18], [20, 20], [22, 20], [30, 20], [40, 20]]

    def test_crossed_elbows(self):
        result, events = reconnect(code([self.left, self.right]))
        self.assertEqual([e["kind"] for e in events], ["X"])
        a, b = profiles(result)
        self.assertLess(np.max(abs(a[:, 1] - 20)), 0.75)
        self.assertLess(np.max(abs(b[:, 0] - 20)), 0.75)
        self.assertGreater(np.ptp(a[:, 0]), 39)

    def test_t(self):
        result, events = reconnect(code([self.left, [[20, 20], [40, 20]]]))
        self.assertEqual([e["kind"] for e in events], ["T"])
        a, b = profiles(result)
        self.assertLess(np.max(abs(a[:, 1] - 20)), 0.75)
        self.assertGreater(np.ptp(b[:, 1]), 19)

    def test_no_false_joins(self):
        for paths in (
            [[[0, 20], [40, 20]], [[20, 0], [20, 40]]],
            [[[0, 20], [40, 20]], [[20, 20], [20, 40]]],
            [[[0, 20], [40, 20]], [[0, 21], [40, 21]]],
            [[[0, 20], [20, 20]], [[20, 20], [20, 40]]],
        ):
            c = code(paths)
            self.assertEqual(reconnect(c), (c, []))

    def test_gap_without_ink(self):
        c = code([[[0, 20], [20, 20]], [[21, 20], [40, 20]]])
        self.assertEqual(reconnect(c, np.zeros((960, 960))), (c, []))


class Soft(unittest.TestCase):
    def test_hard_and_soft(self):
        from soft_fit import blur

        p = np.zeros((128, 128, 4), "f")
        p[20:108, 20:108, 3] = 0.8
        w = np.ones(p.shape[:2], "f")

        def render(layer):
            return over(np.full((128, 128, 3), 200.0, "f"), layer)

        sharp = render(p)
        self.assertIsNone(feather(p, render, sharp, w)[0])
        target = render(blur(p, 7.5))
        effect, q = feather(p, render, target, w)
        self.assertIsNotNone(effect)
        self.assertLess(np.mean(abs(target - render(q))), np.mean(abs(target - sharp)))

    def test_radial(self):
        xy = (np.indices((81, 81)).reshape(2, -1).T - 40).astype("f")
        base = np.full((len(xy), 3), 150.0, "f")
        u = np.maximum(0, 1 - np.linalg.norm(xy, axis=1) / 31)
        w = np.ones(len(xy), "f")
        err = (u * u * (3 - 2 * u))[:, None] * np.array([-50, 0, 50])
        gain, params = optimize(xy, base, err, w, w)
        self.assertGreater(gain, 0)
        self.assertEqual(params[0][:2], (31, 31))
        self.assertEqual(optimize(xy, base, np.zeros_like(err), w, w)[1], None)
