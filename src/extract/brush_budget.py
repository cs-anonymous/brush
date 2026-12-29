"""Compress fitted B6A strokes under a fixed stroke budget."""

import argparse
import ctypes
import json
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np
from scipy.spatial import cKDTree
from brush_gauss import (
    Fit,
    b3,
    compile_kernel,
    decode,
    encode,
    keys,
    normalize,
    out,
    prior,
    save,
)


def load(k, tag="full"):
    ref = cv2.imread(str(prior / f"inputs/{k}.png"), 0) / 255
    f = Fit(
        list(
            decode(
                (out / f"{k}-{tag}.brush").read_text(),
                (out / f"{k}-{tag}.paint").read_bytes(),
            )
        ),
        ref,
    )
    f.render()
    return f


def expand(paths):
    for x, t, r, a, c in paths:
        z = list(t)
        while len(z) < min(7, int(b3.arclength(x)[-1] / 8) + 2):
            if len(z) == 1:
                z.append(1)
            j = np.diff(z).argmax()
            z.insert(j + 1, round(25 * (z[j] + z[j + 1])) / 50)
        yield x, np.array(z), np.interp(z, t, r), np.interp(z, t, a), c


def orient(p, rev):
    x, t, r, a, c = p
    if rev:
        return x[::-1], 1 - t[::-1] if len(t) > 1 else t, r[::-1], a[::-1], c
    return p


def splice(p, q):
    x, t, r, a, c = p
    y, z, w, b, h = q
    gap = np.linalg.norm(x[-1] - y[0])
    if gap < 2:
        joint = (x[-1] + y[0]) / 2
        xy = np.vstack((x[:-1], joint, y[1:]))
    else:
        xy = np.vstack((x, y))
    d = b3.arclength(xy)
    if np.diff(d).min() < 0.8:
        return
    # Allocate knots according to the two existing pressure profiles.
    left = d[len(x) - 1] / d[-1]
    u = d[len(x) if gap >= 2 else len(x) - 1] / d[-1]
    ts = np.linspace(0, 1, 51)

    def profile(v1, v2):
        return np.interp(ts, np.r_[t * left, u + z * (1 - u)], np.r_[v1, v2])

    rv, av = profile(r, w), profile(a, b)
    take = [0, 50]
    for _ in range(5):
        err = (np.interp(ts, ts[take], rv[take]) - rv) ** 2 + 12 * (
            np.interp(ts, ts[take], av[take]) - av
        ) ** 2
        err += 0.0002 * np.min(abs(np.arange(51)[:, None] - take), axis=1) ** 2
        take.append(int(err.argmax()))
        take.sort()
    return xy, ts[take], rv[take], av[take], (c * left + h * (1 - u)) / (1 - u + left)


def proposals(paths, ref):
    ends = []
    for i, (xy, *_) in enumerate(paths):
        if len(xy) < 2:
            continue
        for r, y in enumerate([xy, xy[::-1]]):
            v = y[0] - y[1]
            ends.append((i, r, y[0], v / np.linalg.norm(v)))
    for i, j in sorted(cKDTree([e[2] for e in ends]).query_pairs(14)):
        u, r, x, d = ends[i]
        v, s, y, e = ends[j]
        gap = np.linalg.norm(y - x)
        if (
            u == v
            or d @ e > 0.1
            or min(d @ (y - x), e @ (x - y)) < max(-3, 0.4 * gap - 5)
        ):
            continue
        if gap > 4:
            a, b = np.linspace(x, y, 11)[1:-1].astype(int).clip(0, 1023).T
            if np.mean(ref[b, a]) > 0.72:
                continue
        path = splice(orient(paths[u], not r), orient(paths[v], s))
        if path:
            yield (u, v), path, gap, 1 + d @ e


def evaluate(f, items, steps=36):
    pairs = np.array([it[0][:2] for it in items], np.int32)
    extra = np.array([it[0][2] if len(it[0]) == 3 else -1 for it in items], np.int32)
    g = Fit([it[1] for it in items], f.ref)
    fn = ctypes.CDLL(str(out / "model.so")).evaluate_group
    fn.restype = None
    integer, pointer = ctypes.c_int, ctypes.c_void_p
    fn.argtypes = (
        [integer] + [pointer] * 5 + [integer] + [pointer] * 5 + [integer, pointer]
    )

    def run(steps):
        fn(
            len(f.layout),
            *(x.ctypes.data for x in (f.layout, f.p, f.pos, f.ref, f.blank)),
            len(items),
            *(x.ctypes.data for x in (pairs, g.layout, g.p, g.pos, g.gain)),
            steps,
            extra.ctypes.data,
        )

    if steps:
        run(steps)
        g = Fit(list(normalize(g)), f.ref)
    run(0)
    return g


# Approximate centers of both eyes, in the 1024 crops. Used only in the
# explicitly eye-prioritized variants. No masks are needed when rendering.
centers = dict(
    zip(
        keys,
        [((450, 519), (826, 590)), ((764, 354), (203, 442)), ((632, 448), (395, 448))],
        strict=True,
    )
)


def reduce(f, n, focus=()):
    paths = f.paths()
    items = list(proposals(paths, f.ref))
    gain = f.gain * 1.09
    if focus:
        for i, (x, *_) in enumerate(paths):
            if any(
                (np.abs(x - center) < [123, 82]).all(axis=1).any() for center in focus
            ):
                gain[i] *= 1.75
    # A merge also occupies a slot. If both input lines are cheap to
    # drop, keeping their union may displace a much more important stroke.
    cutoff = np.sort(gain)[-n]
    options = []
    if items:
        g = evaluate(f, items)
        for ((u, v), _, gap, angle), p, loss in zip(items, g.paths(), g.gain):
            price = loss + gap * 0.75 + angle * 9
            benefit = min(gain[u], cutoff) + min(gain[v], cutoff) - cutoff - price
            if benefit > 0:
                options.append((benefit, u, v, p))
    used = set()
    kept = {}
    origins = {}
    for _, u, v, p in sorted(options, key=lambda x: -x[0]):
        if u in used or v in used:
            continue
        kept[v] = p
        origins[v] = [u + 1, v + 1]
        used.update([u, v])
    for i in np.argsort(-gain, kind="stable"):
        if len(kept) >= n:
            break
        if i not in used:
            kept[i] = paths[i]
            origins[i] = [int(i) + 1]
    assert len(kept) == n
    print("candidates", len(items), "merged", len(used) // 2, "budget", n, flush=True)
    return [kept[i] for i in sorted(kept)], [origins[i] for i in sorted(kept)]


def fit(f, paths, tolerance):
    g = Fit(list(expand(paths)), f.ref)
    g.polish(tolerance, 0)
    g = Fit(g.paths(), f.ref)
    g.optimize(60, 0.7, 0.09)
    g = Fit(list(normalize(g)), f.ref)
    g.polish(-1, 2, True)
    return g


def choose(f, other, penalty):
    """Compare replacements on the same background, charging for anchors."""
    trials = [((i, i), p) for i, p in enumerate(other.paths())]
    diff = evaluate(f, trials, 0).gain
    use = diff + penalty * (other.layout[:, 1] - f.layout[:, 1]) < 0
    return Fit(
        [
            q if use[i] else p
            for i, (p, q) in enumerate(zip(f.paths(), other.paths(), strict=True))
        ],
        f.ref,
    )


def refine(f, penalty):
    g = Fit(f.paths(), f.ref)
    g.optimize(40, 0.38, 0.09)
    g = Fit(list(normalize(g)), g.ref)
    g.polish(-1, 2, True)
    g = choose(f, g, penalty)
    g.polish(0.5, 1, True)
    return g


# Fixed allocations for the three 1024 crops. All joint fits use the
# same simplification settings, independently of stroke count.
configs = {
    "compact": (247, 137, 216),
    "lean": (226, 128, 206),
    "edge": (220, 122, 198),
    "tiny": (212, 118, 190),
    "focus": (247, 137, 216),
    "prune": (247, 137, 216),
    "guard": (247, 137, 216),
}


def sharp(path):
    """A turn over 120 degrees between consecutive chords."""
    d = np.diff(path[0], axis=0)
    d /= np.linalg.norm(d, axis=1)[:, None]
    return bool(((d[1:] * d[:-1]).sum(1) < -0.5).any())


def guard(k):
    # Undo suspect joins and reselect, keeping the same number of rows.
    original = load(k).paths()
    fit_before = load(k, "compact")
    groups = json.loads((out / f"{k}-compact.json").read_text())
    items = []
    for path, ids in zip(fit_before.paths(), groups, strict=True):
        if len(ids) == 2 and sharp(path):
            items.extend((original[j - 1], [j]) for j in ids)
        else:
            items.append((path, ids))
    pool = Fit([p for p, _ in items], fit_before.ref)
    pool.render()
    kept = sorted(np.argsort(-pool.gain, kind="stable")[: len(groups)])
    origins = [items[i][1] for i in kept]
    f = Fit([items[i][0] for i in kept], fit_before.ref)
    g = Fit(list(expand(f.paths())), f.ref)
    g.optimize(36, 0.4, 0.09)
    g = Fit(list(normalize(g)), f.ref)
    g.polish(-1, 1, True)
    best = choose(f, g, 2.3)
    paths = [
        a if len(ids) == 2 and sharp(b) else b
        for a, b, ids in zip(f.paths(), best.paths(), origins, strict=True)
    ]
    (out / f"{k}-guard.json").write_text(json.dumps(origins))
    assert len(paths) == configs["guard"][keys.index(k)]
    save(k, "guard", Fit(paths, f.ref))


def experiment(k, tag):
    if tag == "guard":
        return guard(k)
    f = load(k)
    n = configs[tag][keys.index(k)]
    if tag == "prune":
        # Same budget, previous optimizer with deletion only.
        g = Fit(f.paths(f.gain >= np.sort(f.gain)[-n]), f.ref)
        g.polish(2, 0)
        g = Fit(g.paths(), f.ref)
        g.optimize(65, 0.9)
        g = Fit(list(normalize(g)), g.ref)
        g.polish(-1, 2)
    else:
        focus = tag == "focus"
        paths, origins = reduce(f, n, centers[k] if focus else ())
        (out / f"{k}-{tag}.json").write_text(json.dumps(origins))

        def stage(t):
            # Round-trip before comparing alternatives, as in the measurements.
            return Fit(list(decode(*encode(fit(f, paths, t).paths()))), f.ref)

        g = refine(choose(stage(4), stage(12), 2.3), 2.3)
    assert len(g.layout) == n
    save(k, tag, g)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=configs,
        action="append",
        help="Repeat to run selected modes. Default runs all.",
    )
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args()
    compile_kernel()
    with ProcessPoolExecutor(args.jobs) as pool:
        modes = args.mode or configs
        jobs = [
            pool.submit(experiment, k, tag)
            for tag in modes
            if tag != "guard"
            for k in keys
        ]
        for job in jobs:
            job.result()
        if "guard" in modes:
            list(pool.map(guard, keys))
