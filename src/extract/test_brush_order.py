"""Run after brush_order.py with the three original crops."""

import json
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from brush_order import directory, keys, match, pocket_guard
from brush_structure import Part, pack, samples, select_links, unpack


class OrderTests(unittest.TestCase):
    def test_short_arc(self):
        t = np.linspace(0, np.pi, 64)
        q = samples(32 + 10 * np.column_stack((np.cos(t), np.sin(t))))
        arc = Part(1, q, 70, np.ones(len(q)), np.ones(len(q)), 0.1)
        ref = np.ones((64, 96))
        cv2.circle(ref, (32, 32), 10, 0, 3)
        self.assertTrue(pocket_guard(ref)(arc))
        ref[:32] = 1
        self.assertFalse(pocket_guard(ref)(arc))

    def test_matching_conflict(self):
        # The strongest pair alone blocks two compatible continuations.
        choices = [(0.1, 1, 2, 3, False), (1, 1, 4, 4, False), (1, 2, 6, 4, False)]
        parts = list(range(4))
        self.assertEqual(len(select_links(parts, choices)), 2)
        with patch("brush_order.candidates", return_value=choices):
            chosen = match(parts)
        self.assertEqual((chosen[1][0], chosen[2][0]), (4, 6))

    def test_occlusion_and_pupil(self):
        for tag in ("unjoined", "protected", "matching", "deferred"):
            base = directory / f"{keys[0]}-{tag}"
            origins = json.loads(base.with_suffix(".json").read_text())["origins"]
            text = base.with_suffix(".brush").read_text()
            style = base.with_suffix(".paint").read_bytes()
            paths, cuts = unpack(text, style)
            self.assertEqual(pack(paths, cuts), (text, style))
            self.assertEqual(len(cuts[origins.index([48, 47, 45])]), 2)
            for i in (332, 352):
                self.assertEqual([i] in origins, tag != "unjoined")
        for k in keys:
            for ext in ("brush", "paint"):
                self.assertEqual(
                    (directory / f"{k}-matching.{ext}").read_bytes(),
                    (directory / f"{k}-protected.{ext}").read_bytes(),
                )


if __name__ == "__main__":
    unittest.main()
