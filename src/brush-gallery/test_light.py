"""Synthetic fixtures for layer independence and source-over reconstruction."""

import unittest
import numpy as np

from light_layers import fit_overlay, union_rings


class FourLayerTests(unittest.TestCase):
    def test_light_crossing_a_base(self):
        parts = [[[1, 2, 3, 4]], [[5, 6, 7, -2]]]
        self.assertEqual(union_rings(parts, [0, 0], 1), [[[1, 5, 6, 7, 3, 4]]])
        self.assertEqual(union_rings(parts, [-1, 0], 1), [parts[1]])
        self.assertEqual(union_rings(parts, [-1, -1], 0), [])

    def test_internal_highlight_hole(self):
        parts = [[[1, 2, 3], [4, 5, 6]], [[-6, -5, -4]]]
        self.assertEqual(union_rings(parts, [0, 0], 1), [[[1, 2, 3]]])
        self.assertEqual(union_rings(parts, [0, -1], 1), [parts[0]])

    def test_source_over_multiple_materials(self):
        xy = np.indices((20, 20)).reshape(2, -1).T.astype(float)
        base = np.tile([[80.0, 160.0, 220.0], [240.0, 190.0, 110.0]], (200, 1))
        for c in [[22, 14, 48], [245, 252, 218]]:
            delta = 0.45 * (c - base)
            paint = fit_overlay(xy, base, delta, np.ones(len(xy)))
            rgb = np.array(list(bytes.fromhex(paint[0][1:7])))
            a = int(paint[0][-2:], 16) / 255
            self.assertAlmostEqual(a, 0.45, delta=0.015)
            np.testing.assert_allclose(a * (rgb - base), delta, atol=1.6)
        self.assertIsNone(fit_overlay(xy, base, np.zeros_like(base), np.ones(len(xy))))

    def test_linear_overlay(self):
        xy = np.indices((80, 20)).reshape(2, -1).T.astype(float)
        base = np.full((len(xy), 3), 160.0)
        delta = np.repeat((-15 - xy[:, :1]), 3, axis=1)
        paint = fit_overlay(xy, base, delta, np.ones(len(xy)))
        self.assertEqual(len(paint), 3)
        x, y, u, v, lo, hi = paint[2]
        self.assertAlmostEqual(y, v, delta=0.02)
        self.assertEqual(lo[-2:], hi[-2:])
        self.assertNotEqual(lo, hi)
