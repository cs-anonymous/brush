"""Checks for the constrained Brush fit after brush_restore.py."""

import json
import unittest

import numpy as np

from brush_budget import load, evaluate, centers, sharp
from brush_gauss import Fit, grid, keys, overlap
from brush_restore import folder, polish
from brush_structure import MaskedFit, pack, unpack, structure_stats
from strips import secondary, pair


class RestoreTests(unittest.TestCase):
    def test_joint_three(self):
        lines = [
            np.column_stack((np.arange(70) + 10 * i, np.full(70, 50 + 1.3 * i)))[
                :: (-1) ** i
            ]
            for i in range(5)
        ]
        local = pair(*lines[:2])
        ((score, q, features),) = secondary(lines, [(0, 1), (2, 3)], [(0, 1, 2)])
        self.assertEqual(len(features), 33)
        self.assertGreaterEqual(score, 0.5)
        self.assertGreater(q[:, 0].max(), local[1][:, 0].max() + 8)
        self.assertLess(q[:, 0].min(), 1)
        np.testing.assert_array_equal(pair(*lines[:2])[2], local[2])
        with self.assertRaises(ValueError):
            secondary(lines, [(0, 1), (1, 2)], [(0, 1, 2)])
        np.testing.assert_array_equal(pair(*lines[:2])[2], local[2])

    def test_third_layer(self):
        def path(y):
            return (
                np.array([[0, y], [80, y]]),
                np.array([0.0]),
                np.array([3.0]),
                np.array([0.7]),
                0.1,
            )

        ref = np.ones((1024, 1024))
        paths = [path(y) for y in (10, 20, 30)]
        f = Fit(paths, ref)
        f.render()
        trial = evaluate(f, [((0, 1, 2), paths[0])], 0)
        one = Fit(paths[:1], ref)
        one.render()
        self.assertAlmostEqual(
            trial.gain[0], 0.91 * (f.blank - one.blank).sum(), places=5
        )

    def test_cut_survives_simplification(self):
        xy = np.array([[x, 40] for x in [0, 8, 24, 48, 56, 64]], float)
        path = xy, np.linspace(0, 1, 5), np.full(5, 3.0), np.full(5, 0.8), 0.1
        ref = np.ones((1024, 1024))
        g = MaskedFit([path], ref, [[2]])
        h, cuts = polish(g, 1, 0, 1)
        self.assertEqual(cuts, [[1]])
        x, t, *_ = h.paths()[0]
        self.assertEqual(len(t), 2)
        np.testing.assert_array_equal(x[1:3], xy[2:4])
        self.assertTrue(np.all(h.blank[:, 24:48] == 1))
        self.assertTrue(np.all(h.blank[40, 1:24] < 0.5))

    def test_reopen(self):
        points = 0
        for k in keys:
            prefix = folder / f"{k}-restore"
            data = (
                prefix.with_suffix(".brush").read_text(),
                prefix.with_suffix(".paint").read_bytes(),
            )
            paths, cuts = unpack(*data)
            self.assertEqual(pack(paths, cuts), data)
            meta = json.loads(prefix.with_suffix(".json").read_text())
            self.assertTrue(
                any(len(s["ids"]) == 3 for group in meta["strips"] for s in group)
            )
            if k == keys[0]:
                self.assertEqual(len(cuts[meta["origins"].index([48, 47, 45])]), 2)
            for (xy, *_), ids, groups in zip(
                paths, meta["origins"], meta["strips"], strict=True
            ):
                points += len(xy)
                self.assertLessEqual(abs(np.diff(xy, axis=0)).max(), 260 * grid + 1e-6)
                for s in groups:
                    self.assertEqual(len(s["ids"]), len(s["fragments"]))
                    self.assertTrue(set(s["ids"]) <= set(ids))
            f = MaskedFit(paths, load(k, "unjoined").ref, cuts)
            f.render()
            self.assertEqual(structure_stats(paths, cuts, k, f.ref)["sharp_runs"], 0)
            ref, img = np.rint(f.ref * 255), np.rint(f.blank * 255)
            self.assertGreater(overlap(ref, img), 0.9)
            self.assertFalse(any(sharp(p) for p in paths))
            for x, y in centers[k]:
                roi = np.s_[y - 72 : y + 72, x - 110 : x + 110]
                self.assertGreater(overlap(ref[roi], img[roi]), 0.9)
        self.assertLess(points, 3400)


if __name__ == "__main__":
    unittest.main()
