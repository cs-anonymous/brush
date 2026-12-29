"""Native pair regression tests and checks on the exported B6A crops."""

import json
import unittest
import numpy as np

from brush_gauss import keys
from brush_strips import neighbors, safe
from brush_structure import pack, samples, unpack
from test_brush_structure import line
from strips import pair, folder


class StripTests(unittest.TestCase):
    def test_reverse_partial_overdraw(self):
        a = line(1, [10, 50], [80, 50])
        b = line(2, [110, 52], [40, 52])
        score, q, features = pair(a.xy, b.xy)
        self.assertEqual(len(features), 27)
        self.assertGreaterEqual(score, 0.5)
        self.assertLess(abs(q[:, 1] - 51).max(), 0.2)
        self.assertAlmostEqual(q[:, 0].min(), 10, delta=0.2)
        self.assertAlmostEqual(q[:, 0].max(), 110, delta=0.2)
        ref = np.ones((128, 128))
        ref[48:54] = 0
        self.assertTrue(safe(a, b, samples(q), ref))
        self.assertEqual(len(list(neighbors([a, b], ref))), 1)

    def test_parallel_contours(self):
        a = line(1, [10, 50], [80, 50])
        b = line(2, [80, 54], [10, 54])
        score, q, _ = pair(a.xy, b.xy)
        self.assertGreaterEqual(score, 0.5)
        ref = np.ones((128, 128))
        ref[49:51] = 0
        ref[53:55] = 0
        self.assertFalse(safe(a, b, samples(q), ref))
        self.assertFalse(list(neighbors([a, b], ref)))

    def test_bend(self):
        a = line(1, [10, 50], [80, 50])
        b = line(2, [80, 50], [80, 110])
        self.assertFalse(list(neighbors([a, b], np.zeros((128, 128)))))

    def test_rejected_pair(self):
        a = line(1, [10, 50], [80, 50])
        b = line(2, [80, 65], [10, 65])
        score, _, _ = pair(a.xy, b.xy)
        self.assertLess(score, 0.5)

    def test_round_trip(self):
        for k in keys:
            p = folder / f"{k}-tails"
            meta = json.loads(p.with_suffix(".json").read_text())
            text = p.with_suffix(".brush").read_text()
            style = p.with_suffix(".paint").read_bytes()
            paths, cuts = unpack(text, style)
            self.assertEqual(pack(paths, cuts), (text, style))
            self.assertTrue(any(meta["strips"]))
            for ids, groups in zip(meta["origins"], meta["strips"], strict=True):
                for group in groups:
                    self.assertGreaterEqual(group["score"], 0.5)
                    self.assertTrue(set(group["ids"]) <= set(ids))
            if k == keys[0]:
                self.assertEqual(len(cuts[meta["origins"].index([48, 47, 45])]), 2)
                self.assertIn([332], meta["origins"])
                self.assertIn([352], meta["origins"])


if __name__ == "__main__":
    unittest.main()
