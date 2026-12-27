"""One coordinate descent pass on composite ink with a sparse width prior."""

from pathlib import Path
import sys
import cv2
import numpy as np
from scipy.interpolate import PchipInterpolator

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root.parent))
from experiment import b3, b6, coverage  # noqa: E402

output = root / "gentle" if "--gentle" in sys.argv else root
gentle = output != root
cv2.setNumThreads(1)
theta = np.arange(24) * np.pi / 12
circle = np.stack([np.cos(theta), np.sin(theta)], axis=1)


def target(k):
    return cv2.resize(
        coverage(root.parents[2] / f"{k}-input.png"),
        (960, 960),
        interpolation=cv2.INTER_AREA,
    )


def params(w):
    t, v = b3.profile(w.replace(",", " "), 32)
    return np.rint(t * 100).astype(int), np.rint(v * 32).astype(int)


def field(t, v):
    return ",".join(
        f"{x}:{y}" if 0 < x < 100 else str(y) for x, y in zip(t, v, strict=True)
    )


class Local:
    def __init__(self, line):
        w, self.og = line.split("\t", 1)
        self.t, self.v = params(w)
        xy = b3.curve(b6.anchors(*self.og.split("\t"), 26))
        d = b3.arclength(xy)
        self.u = d * 100 / d[-1] if d[-1] else d
        pad = self.v.max() / 64 + 2
        x, y = np.floor(xy.min(0) - pad).astype(int).clip(0, 959)
        a, b = np.ceil(xy.max(0) + pad).astype(int).clip(1, 960)
        self.box = np.s_[y:b, x:a]
        self.centers = ((xy - [x, y]) * 5 - 0.5)[:, None, :]
        self.mask = np.empty(((b - y) * 5, (a - x) * 5), np.uint8)
        self.alpha = self.render(self.t, self.v)
        del self.mask

    def render(self, t, v):
        w = (
            PchipInterpolator(t, v)(self.u.clip(0, 100))
            if len(v) > 1
            else np.full(len(self.u), v[0])
        )
        rings = np.rint(
            (self.centers + np.maximum(0.05, w * 5 / 64 - 0.5)[:, None, None] * circle)
            * 16
        ).astype(np.int32)
        mask = self.mask
        mask.fill(0)
        if len(rings) == 1:
            cv2.fillConvexPoly(mask, rings[0], 255, shift=4)
        for i in range(len(rings) - 1):
            cv2.fillConvexPoly(
                mask, cv2.convexHull(rings[i : i + 2].reshape(-1, 2)), 255, shift=4
            )
        return (
            cv2.resize(mask, None, fx=0.2, fy=0.2, interpolation=cv2.INTER_AREA) / 255
        )

    def improve(self, other, ink, bias):
        self.mask = np.empty(tuple(np.array(other.shape) * 5), np.uint8)

        def score(a, v):
            y = 1 - other * (1 - a)
            return (
                np.abs(ink - y).sum()
                - bias * y.sum()
                + (0.10 if gentle else 0.32) * len(v)
                + (0.06 if gentle else 0.15) * np.abs(np.diff(v)).sum() / 32
            )

        t, v = self.t, self.v
        if gentle:
            coords = self.centers[
                np.searchsorted(self.u, self.t).clip(0, len(self.u) - 1), 0, :
            ]
            x, y = np.floor((coords + 0.5) / 5).astype(int).T
            visibility = other[
                y.clip(0, other.shape[0] - 1), x.clip(0, other.shape[1] - 1)
            ]
        best = score(self.alpha, v)

        def try_curve(tx, vx):
            nonlocal best, t, v
            a = self.render(tx, vx)
            s = score(a, vx)
            if gentle:
                # Penalize departures from the original knots only where other strokes do not obscure them.
                fitted = np.interp(self.t, tx, vx)
                s += 0.065 * np.sum(np.abs(fitted - self.v) * visibility)
            if s < best:
                best, t, v, self.alpha = s, tx, vx, a

        # Test deletion in the presence of surrounding ink, then soften peaks.
        for _ in range(4):
            n = len(t)
            for i in range(1, n - 1):
                if len(t) != n:
                    break
                try_curve(np.delete(t, i), np.delete(v, i))
            if len(t) == n:
                break
        if len(t) == 2:
            try_curve(t[:1], np.array([round(v.mean())]))
        for i in range(len(t)):
            for delta in (-6, 6, -2, 2):
                vx = v.copy()
                vx[i] += delta
                if vx[i] >= 6 and vx[i] <= self.v.max() + 8:
                    try_curve(t, vx)
        del self.mask
        return field(t, v) + "\t" + self.og


def refine(text, ink):
    head, cols, *rows = text.splitlines()
    paths = [Local(r) for r in rows]
    # Maintain suffix transparency and updated prefix separately to avoid division by zero.
    back = np.ones_like(ink)
    for p in reversed(paths):
        p.behind = back[p.box].copy()
        back[p.box] *= 1 - p.alpha
    bias = np.abs(ink + back - 1).sum() / (ink.sum() + (1 - back).sum())
    front = np.ones_like(ink)
    out = []
    for p in paths:
        out.append(p.improve(front[p.box] * p.behind, ink[p.box], bias))
        front[p.box] *= 1 - p.alpha
    return "\n".join([head, cols, *out]) + "\n"


def run(path):
    k = path.stem
    data = refine(path.read_text(), target(k))
    out = data.splitlines()[2:]
    (output / "fit" / path.name).write_text(data)
    print(k, len(out), sum(len(r.split(",")) - 1 for r in out), flush=True)


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(8) as pool:
        list(pool.map(run, sorted((root.parent / "scores").glob("*.brush"))))
