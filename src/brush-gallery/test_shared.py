"""Small topology fixtures, independent of the 32 gallery illustrations."""

import unittest
import numpy as np
from shared import mesh, contours, N, paint_fit, solve


class SharedTest(unittest.TestCase):
    def draw(self, points, labels):
        m = mesh(
            [np.array(points, float)], np.full((N, N, 3), 130, "u1"), (0, 0, 40, 40)
        )
        centers = m[0][m[1]].mean(1)
        ids = np.array([labels(x, y) for x, y in centers], int)
        return contours(m, ids, ids.max() + 1)

    def test_divider(self):
        _, edges, faces, stats = self.draw(
            [[20, 0], [20, 10], [20, 40]], lambda x, y: x > 20
        )
        self.assertEqual(stats["shared"], 1)
        k = next(i for i, e in enumerate(edges, 1) if len(e) == 5)
        self.assertEqual(set(edges[k - 1][3:]), {0, 1000000})
        self.assertTrue(
            (k in faces[0][0] and -k in faces[1][0])
            or (-k in faces[0][0] and k in faces[1][0])
        )

    def test_internal_ink(self):
        _, edges, faces, stats = self.draw([[20, 0], [20, 40]], lambda x, y: 0)
        self.assertEqual((len(faces), len(edges), stats["shared"]), (1, 4, 0))

    def test_island(self):
        _, _, faces, stats = self.draw(
            [[8, 8], [8, 32], [32, 32], [32, 8], [8, 8]],
            lambda x, y: 8 < x < 32 and 8 < y < 32,
        )
        self.assertEqual(list(map(len, faces)), [2, 1])
        self.assertEqual(stats["touch"], 1)
        self.assertAlmostEqual(stats["reused"], 96.0)

    def test_gaps(self):
        # Before polygon simplification. Small contrast across large gaps
        # is deliberately included to measure the failure case.
        for gap in (0, 4, 16, 40):
            for contrast in (0, 8, 24, 100):
                img = np.full((N, N, 3), 100, "u1")
                img[:, 64:] += contrast
                paths = [
                    np.array([[64.0, 0], [64.0, 64 - gap // 2]]),
                    np.array([[64.0, 64 + gap // 2], [64.0, 128]]),
                ]
                m = mesh(paths, img, (0, 0, 128, 128))
                labels, owner, _ = solve(m, img, 30000)
                face = labels[owner[:128, :128]]
                self.assertEqual(len(np.unique(face)), 2 if contrast else 1)
                if contrast:
                    leakage = sum(
                        min((face[:, :64] == k).sum(), (face[:, 64:] == k).sum())
                        for k in np.unique(face)
                    )
                    self.assertLessEqual(leakage, 128 if contrast == 8 else 0)

    def test_paint(self):
        xy = np.mgrid[:24, :10].reshape(2, -1).T.astype(float)
        rgb = np.tile((xy[:, 0] * 8)[:, None], (1, 3))
        w = np.ones(len(rgb))
        self.assertIsNone(paint_fit(xy, rgb * 0, w)[1])
        self.assertIsNotNone(paint_fit(xy, rgb, w)[1])


if __name__ == "__main__":
    unittest.main()
