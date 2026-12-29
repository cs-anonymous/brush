import unittest
import numpy as np
from flow import bridges, smooth, guide


def segment(start):
    x = np.arange(start, start + 17.0)
    return np.column_stack((x, x * 0 + 12, x * 0 + 0.8))


class FlowTests(unittest.TestCase):
    def test_chain_requires_ink(self):
        parts = [segment(0), segment(24)[::-1], segment(48)]
        ink = np.zeros((32, 70))
        self.assertFalse(bridges(parts, ink))
        ink[11:13] = 0.25
        chains = bridges(parts, ink)
        self.assertEqual(len(chains), 1)
        self.assertEqual([k for k, _ in chains[0]], [0, 1, 2])

    def test_parallel_is_not_continuation(self):
        p = segment(0)
        self.assertFalse(bridges([p, p + [0, 4, 0]], np.ones((32, 32))))

    def test_wobble(self):
        p = segment(0)
        self.assertIs(smooth(p), p)
        p[:, 1] += np.sin(p[:, 0] * np.pi / 5)
        q = smooth(p)
        self.assertLess(
            np.linalg.norm(np.diff(q[:, 1], 2)), np.linalg.norm(np.diff(p[:, 1], 2))
        )
        np.testing.assert_allclose(q[[0, -1]], p[[0, -1]])
        np.testing.assert_array_equal(q[:, 2], p[:, 2])

    def test_wrong_revision(self):
        with self.assertRaises(ValueError):
            guide("other", None, {"sha256": "abc"})
