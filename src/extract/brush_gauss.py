"""Fit soft Brush strokes to the three JKL crops without changing B6A."""

import argparse
import ctypes
import sys
import time
import subprocess
from pathlib import Path
import numpy as np
import cv2
from paths import here, root, prior, keys
from splat_view import overlap

sys.path[:0] = [
    str(here / "src/brush"),
    str(here / "src/line-art/strokes/compact/b6/pressure"),
]
import b3  # noqa: E402
import b6  # noqa: E402
import alpha  # noqa: E402

out = root / "brush-gauss"
scale = 1024 / 960
grid = scale / 4
dr = scale / 32


def compile_kernel():
    out.mkdir(exist_ok=True)
    subprocess.run(
        [
            "g++",
            "-std=c++17",
            "-O3",
            "-ffast-math",
            "-shared",
            "-fPIC",
            Path(__file__).with_suffix(".cpp"),
            "-o",
            out / "model.so",
        ],
        check=True,
    )


def initial(file):
    for line in file.read_text().splitlines()[2:]:
        w, o, g = line.split("\t")
        xy = b6.anchors(o, g, 26) * scale
        t, v = b3.profile(alpha.decode(w).replace(",", " "), 32)
        length = b3.arclength(xy)[-1]
        count = min(7, int(length / 22) + 2) if length > 6 else 1
        ts = list(t)
        if count > 1 and len(ts) == 1:
            ts.append(1.0)
        while len(ts) < count:
            i = np.argmax(np.diff(ts))
            ts.insert(i + 1, round((ts[i] + ts[i + 1]) * 25) / 50)
        d = np.interp(ts, t, v) * scale
        yield (
            xy,
            np.array(ts),
            np.clip(1.75 + 0.55 * d, 1.6, 5),
            np.clip(0.24 * d, 0.09, 0.97),
            0.14,
        )


class Fit:
    def __init__(self, paths, ref):
        self.ref = np.ascontiguousarray(ref, dtype=np.float64)
        if self.ref.shape != (1024, 1024) or not paths:
            raise ValueError("Expected paths and a 1024 × 1024 grayscale crop")
        sizes = [(len(x), len(t)) for x, t, *_ in paths]
        starts = np.cumsum([0] + [max(a, b) for a, b in sizes])
        self.layout = np.array(
            [(i, a, b) for i, (a, b) in zip(starts, sizes)], np.int32
        )
        self.p = np.zeros((starts[-1], 5))
        self.pos = np.zeros(len(self.p))
        for (i, n, m), (xy, t, r, a, c) in zip(self.layout, paths, strict=True):
            self.p[i : i + n, :2] = xy
            self.p[i : i + m, 2] = r
            self.p[i : i + m, 3] = a
            self.p[i, 4] = c
            self.pos[i : i + m] = t
        self.model = ctypes.CDLL(str(out / "model.so")).render
        self.model.restype = None
        self.model.argtypes = (
            [ctypes.c_int] + [ctypes.c_void_p] * 7 + [ctypes.c_double] * 2
        )
        self.grad = np.zeros_like(self.p)
        self.blank = np.empty_like(self.ref)
        self.gain = np.empty(len(paths))
        self.init = self.p.copy()

    def paths(self, mask=None):
        if mask is None:
            mask = np.ones(len(self.layout), bool)
        return [
            (
                self.p[i : i + n, :2],
                self.pos[i : i + m],
                self.p[i : i + m, 2],
                self.p[i : i + m, 3],
                self.p[i, 4],
            )
            for i, n, m in self.layout[mask]
        ]

    def render(self, eps=0.03, bias=0):
        self.grad.fill(0)
        self.model(
            len(self.layout),
            *(
                a.ctypes.data
                for a in (
                    self.layout,
                    self.p,
                    self.pos,
                    self.ref,
                    self.blank,
                    self.grad,
                    self.gain,
                )
            ),
            eps,
            bias,
        )

    def score(self):
        return 1 - np.abs(self.blank - self.ref).sum() / (
            2 * self.ref.size - self.ref.sum() - self.blank.sum()
        )

    def optimize(self, steps, rate=1, bias=0):
        m = np.zeros_like(self.p)
        v = m.copy()
        lr = np.array([0.145, 0.145, 0.16, 0.046, 0.032]) * rate
        for j in range(steps):
            decay = 0.04 + 0.96 * (1 - j / steps) ** 1.2
            self.render(0.012 + 0.075 * decay, bias)
            g = self.grad
            g[:, :2] += 0.025 * (self.p[:, :2] - self.init[:, :2])
            m = 0.87 * m + 0.13 * g
            v = 0.97 * v + 0.03 * g * g
            self.p -= lr * decay * m / (np.sqrt(v) + 1e-6)
            self.p[:, 2:] = self.p[:, 2:].clip([0.45, 0.01, 0], [5, 0.999, 0.74])
            self.p[:, :2] = np.clip(
                self.p[:, :2], self.init[:, :2] - 5, self.init[:, :2] + 5
            )
            if j in (0, 19, 49, steps - 1):
                print(
                    "iter",
                    j,
                    len(self.layout),
                    self.score(),
                    np.percentile(self.gain, [10, 20, 30, 50]),
                    flush=True,
                )

    def snap(self):
        unit = np.array([grid, grid, dr, 1 / 255, 1 / 255])
        self.p[:] = np.rint(self.p / unit) * unit
        self.p[:, 3] = np.minimum(self.p[:, 3], 254 / 255)

    def polish(self, tolerance, passes, adapt=False):
        fn = ctypes.CDLL(str(out / "model.so")).polish
        fn.restype = None
        fn.argtypes = (
            [ctypes.c_int]
            + [ctypes.c_void_p] * 5
            + [ctypes.c_double, ctypes.c_int, ctypes.c_int]
        )
        self.render()
        fn(
            len(self.layout),
            *(
                a.ctypes.data
                for a in (self.layout, self.p, self.pos, self.ref, self.blank)
            ),
            tolerance,
            passes,
            adapt,
        )
        self.render()


def join(paths):
    """One-to-one pairs of nearby ends with consistent tangents, once only."""
    from scipy.spatial import cKDTree

    ends = []
    for i, (xy, *_) in enumerate(paths):
        if len(xy) < 2:
            continue
        for rev, x in enumerate((xy, xy[::-1])):
            tangent = x[0] - x[1]
            ends.append((i, rev, x[0], tangent / np.linalg.norm(tangent)))
    pairs = []
    for i, j in sorted(cKDTree([a[2] for a in ends]).query_pairs(6)):
        u, _, x, d = ends[i]
        v, _, y, e = ends[j]
        dist = np.linalg.norm(y - x)
        if u == v or d @ e > -0.85 or (y - x) @ d < -1.0 or (x - y) @ e < -1.0:
            continue
        if dist > 2 and min((y - x) @ d, (x - y) @ e) < 0.72 * dist:
            continue
        pairs.append((dist + 6 * (1 + d @ e), i, j))
    used = set()

    def orient(i, reverse):
        x, t, r, a, _ = paths[i]
        if reverse:
            return x[::-1], 1 - t[::-1] if len(t) > 1 else t, r[::-1], a[::-1]
        return x, t, r, a

    for _, i, j in sorted(pairs):
        u, left_rev, *_ = ends[i]
        v, h, *_ = ends[j]
        if u in used or v in used:
            continue
        x, t, r, a = orient(u, not left_rev)
        y, z, w, b = orient(v, h)
        q = np.vstack([x[:-1], (x[-1] + y[0]) / 2, y[1:]])
        if np.linalg.norm(np.diff(q, axis=0), axis=1).min() < 1:
            continue
        d = b3.arclength(q)
        cut = d[len(x) - 1] / d[-1]
        ts = np.rint(np.linspace(0, 50, min(7, len(t) + len(z) + 1))) / 50

        def splice(v1, v2):
            return np.where(
                ts < cut,
                np.interp(ts / cut, t, v1),
                np.interp((ts - cut) / (1 - cut), z, v2),
            )

        yield q, ts, splice(r, w), splice(a, b), 0.14
        used.update([u, v])
    for i, p in enumerate(paths):
        if i not in used:
            yield p


def normalize(fit):
    fit.snap()
    for xy, t, r, a, c in fit.paths():
        pts = np.rint(xy / grid).astype(int)
        pts = b6.split(pts[np.r_[True, np.diff(pts, axis=0).any(axis=1)]], 26)
        if len(pts) == 1:
            t, r, a = t[:1], r[:1], a[:1]
        yield pts * grid, t, r, a, c


def encode(paths):
    rows = []
    style = bytearray(b"BGa1")
    for xy, t, r, a, c in paths:
        codes = np.rint(r / dr).astype(int) * 2
        w = alpha.letter(codes[0])
        for pos, v in zip(t[1:-1], codes[1:-1], strict=True):
            w += alpha.letter(round(pos * 100)) + alpha.letter(v)
        if len(t) > 1:
            w += alpha.letter(codes[-1])
        rows.append(w + "\t" + b6.geometry(np.rint(xy / grid).astype(int), 26))
        style.extend(np.rint(np.r_[c, a] * 255).astype("uint8").tobytes())
    return b6.header(26).replace("!!B6", "!!B6A") + "\n".join(rows) + "\n", bytes(style)


def decode(text, style):
    assert alpha.convert(alpha.convert(text, True)) == text and style[:4] == b"BGa1"
    offset = 4
    for line in text.splitlines()[2:]:
        w, o, g = line.split("\t")
        xy = b6.anchors(o, g, 26) * scale
        t, d = b3.profile(alpha.decode(w).replace(",", " "), 32)
        c, *a = style[offset : offset + 1 + len(t)]
        offset += 1 + len(t)
        assert len(a) == len(t) and max(a) < 255 and min(a) > 0
        yield xy, t, d * scale / 2, np.array(a) / 255, c / 255
    assert offset == len(style)


def save(k, tag, fit):
    prefix = out / f"{k}-{tag}"
    text, style = encode(fit.paths())
    prefix.with_suffix(".brush").write_text(text)
    prefix.with_suffix(".paint").write_bytes(style)
    f = Fit(list(decode(text, style)), fit.ref)
    f.render()
    img = np.rint(f.blank * 255).astype("uint8")
    cv2.imwrite(str(prefix.with_suffix(".png")), img)
    print(
        k,
        tag,
        "n",
        len(f.layout),
        "points",
        f.layout[:, 1].sum(),
        "bytes",
        len(text) + len(style),
        "score",
        overlap(np.rint(f.ref * 255), img),
        flush=True,
    )
    return f


def run(k, vmv=False):
    start = time.time()
    crop = here / "build/scales" / k / "crop/1024"
    image = crop / "line.png" if vmv else prior / f"inputs/{k}.png"
    ref = cv2.imread(str(image), 0) / 255.0
    if vmv:
        paths = list(initial(crop / "final.brush"))
        modes = [("vmv", 22, 9)]
    else:
        paths = list(initial(root / k / "segments.brush"))
        direct = Fit(paths, ref)
        save(k, "initial", direct)
        direct.optimize(75)
        save(k, "direct", Fit(list(normalize(direct)), ref))
        modes = [("balanced", 22, 9), ("light", 38, 9), ("stress", 42, 32)]
    fit = Fit(list(join(paths)), ref)
    fit.optimize(75)
    fit = Fit(list(normalize(fit)), ref)
    if not vmv:
        fit = save(k, "joined", fit)
    fit.polish(0.32, 1)
    if not vmv:
        fit = save(k, "full", fit)
    for tag, threshold, tolerance in modes:
        f = Fit(fit.paths(fit.gain > threshold), ref)
        f.polish(tolerance, 0)
        # Repack after deleting anchors. Optimize the new spline, then search
        # neighboring quantized coordinates without further deletions.
        f = Fit(f.paths(), ref)
        f.optimize(42, 0.56)
        f = Fit(list(normalize(f)), ref)
        f.polish(-1, 2)
        save(k, tag, f)
    print(k, "seconds", time.time() - start, flush=True)


def experiment(k, vmv_only):
    if not vmv_only:
        run(k)
    run(k, vmv=True)


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--vmv-only",
        action="store_true",
        help="Only read the existing VMV B6A and line.png pairs.",
    )
    parser.add_argument("images", nargs="*")
    args = parser.parse_args()
    images = args.images or keys
    if not set(images) <= set(keys):
        parser.error("Sample IDs: " + ", ".join(keys))
    compile_kernel()
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(experiment, images, [args.vmv_only] * len(images)))
