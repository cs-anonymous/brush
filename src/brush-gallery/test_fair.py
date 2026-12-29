"""Small vectorization and geometry regression fixtures without illustration data."""

import unittest
import numpy as np

from fair_ink import refit
from fair_edges import points, cubic, smooth
from fair_layers import palette, enrich
from compress import b6


class SmoothTest(unittest.TestCase):
    def test_crossing(self):
        a = np.array(
            [[0, 10], [9, 10], [17, 10], [20, 12], [24, 10], [32, 10], [40, 10]]
        )
        b = np.array([[20, 0], [20, 22]])
        head = "!!B6A\t960\t4\t32\t26\n**W\t**O\t**G\n"
        src = head + "".join("eu\t" + b6.geometry(p * 4, 26) + "\n" for p in [a, b])
        code = refit(src)
        first, second = points(code)
        np.testing.assert_array_equal(first[[0, -1]], a[[0, -1]])
        np.testing.assert_array_equal(second, b)
        self.assertLess(np.max(abs(first[:, 1] - 10)), 2)
        self.assertLessEqual(len(first), len(a))
        self.assertEqual(code.count("eu\t"), 2)

    def test_cubic(self):
        path = np.array([[0.0, 0.0], [4.0, 5.0], [9.0, 9.0], [16.0, 7.0], [18.0, 4.0]])
        c, trial = cubic(path, 1000)
        self.assertEqual(c[0], "C")
        self.assertEqual(len(c[1]) % 6, 4)
        np.testing.assert_array_equal(trial[[0, -1]], path[[0, -1]])

    def test_conflict_keeps_original(self):
        # Cutting the corner would cross a segment below the old tip.
        a = np.array([[0.0, 0.0], [3.0, 0.4], [6.0, 0.0]])
        b = np.array([[3.0, -1.0], [3.0, 0.1]])
        obj = dict(grid=1000, edges=[[0, 1, [3000, 400]], [2, 3]])
        smooth(obj, [a, b])
        self.assertEqual(obj["edges"][0], [0, 1, [3000, 400]])

    def test_same_paint_across_a_gap(self):
        rgb = np.array([[[23, 162, 84], [224, 90, 41], [23, 163, 84]]], dtype="u1")
        labels = palette([np.array([i]) for i in range(3)], rgb, (0, 0, 3, 1))
        self.assertEqual(labels[0], labels[-1])
        self.assertNotEqual(labels[0], labels[1])

    def test_ramp(self):
        xy = np.indices((81, 12)).reshape(2, -1).T.astype(float)
        base = np.full((len(xy), 3), 140.0)
        delta = np.repeat((60 - abs(xy[:, :1] - 40) * 1.4), 3, axis=1)
        paint = ["#d4d4d480", []]
        enrich(paint, xy, base, delta, np.ones(len(xy)))
        self.assertGreaterEqual(len(paint[2]), 7)
        self.assertTrue(all(v.endswith("80") for v in paint[2][4:]))
