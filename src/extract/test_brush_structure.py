"""Geometric invariants and ink tests. Run after brush_structure.py."""

import json
import unittest

import numpy as np

from brush_structure import (
    MaskedFit,
    Part,
    assemble,
    chains,
    folder,
    keys,
    links,
    pack,
    samples,
    suppress,
    unpack,
)


def line(i, a, b):
    q = samples(np.array([a, b], float))
    return Part(i, q, len(q), np.full(len(q), 3.0), np.full(len(q), 0.8), 0.1)


class StructureTests(unittest.TestCase):
    def test_parallel(self):
        ref = np.ones((128, 128))
        left = line(1, [12, 64], [90, 64])
        right = line(2, [86, 68], [14, 68])
        ref[62:70] = 0
        self.assertEqual(len(suppress([left, right], ref, 6)[0]), 1)
        ref[65:67] = 1
        self.assertEqual(len(suppress([left, right], ref, 6)[0]), 2)

    def test_direction_and_crossing(self):
        first = line(1, [10, 60], [65, 60])
        second = line(2, [147, 60], [95, 60])
        cross = line(3, [81, 15], [81, 105])
        turn = line(4, [66, 61], [69, 115])
        self.assertFalse(links([first, turn]))
        self.assertFalse(links([first, second]))
        parts = [first, second, cross]
        groups = list(chains(parts, links(parts)))
        self.assertEqual([len(seq) for seq in groups], [2, 1])
        ref = np.ones((1024, 1024))
        path, gaps = assemble(groups[0], 1, ref)
        cut = MaskedFit([path], ref, [gaps])
        cut.render()
        self.assertTrue(np.all(cut.blank[:, 65:95] == 1))
        self.assertTrue(np.all(cut.blank[60, 12:64] < 0.5))
        self.assertTrue(np.all(cut.blank[60, 96:145] < 0.5))

    def test_brow(self):
        for tag in ("structure", "detail"):
            base = folder / f"{keys[0]}-{tag}"
            text = base.with_suffix(".brush").read_text()
            style = base.with_suffix(".paint").read_bytes()
            origins = json.loads(base.with_suffix(".json").read_text())["origins"]
            paths, cuts = unpack(text, style)
            self.assertEqual(pack(paths, cuts), (text, style))
            row = origins.index([87, 86, 84])
            self.assertEqual(len(cuts[row]), 2)
            path = paths[row]
            ref = np.ones((1024, 1024))
            actual = MaskedFit([path], ref, [cuts[row]])
            reveal = MaskedFit([path], ref, [[]])
            actual.render()
            reveal.render()
            for j in cuts[row]:
                # These intervals span the two crossings, away from all other rows.
                x, y = np.mean(path[0][j : j + 2], axis=0).astype(int)
                self.assertEqual(actual.blank[y, x], 1)
                self.assertLess(reveal.blank[y, x], 0.998)
            for left, right in ((360, 425), (455, 505), (544, 612)):
                self.assertLess(actual.blank[:, left:right].min(), 0.98)


if __name__ == "__main__":
    unittest.main()
