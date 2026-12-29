"""Compare pairwise StripMaker consolidation upstream of Brush linking."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
import numpy as np
from scipy.spatial import cKDTree
from scipy.ndimage import map_coordinates
from brush_gauss import compile_kernel, keys
from brush_budget import load
from brush_order import pocket_guard
from brush_structure import Part, collision, samples, suppress, run, angles
from strips import pair, folder


def neighbors(parts, ref):
    boxes = [(a.xy.min(0), a.xy.max(0)) for a in parts]
    for i, a in enumerate(parts):
        lo, hi = boxes[i]
        for j, b in enumerate(parts[:i]):
            if (
                a.loop
                or b.loop
                or a.src == b.src
                or (lo > boxes[j][1] + 9).any()
                or (boxes[j][0] > hi + 9).any()
            ):
                continue
            x, y = sorted([a.xy, b.xy], key=len)
            common = collision(x, y, ref, 9)
            if common.sum() >= max(8, len(x) * 0.22):
                yield i, j, common.sum()


def safe(a, b, q, ref, loose=False):
    # Reject divergent tails and distinct contours before replacing the two originals.
    if (
        len(q) < max(len(a.xy), len(b.xy)) * 0.94
        or angles(q, 5)[1:-1].max(initial=0) > 60
    ):
        return False
    tree = cKDTree(q)
    for p in (a, b):
        d = tree.query(p.xy)[0]
        if np.quantile(d, 0.95) > (5 if loose else 3.6) or d.max() > (
            8 if loose else 6
        ):
            return False
    x, y = sorted([a.xy, b.xy], key=len)
    d, ix = cKDTree(y).query(x)
    near = d < 8
    if near.sum() < 8:
        return False

    def ink(points):
        return 1 - map_coordinates(ref, (points - 0.5).T[::-1], order=1, mode="nearest")

    left, right = x[near], y[ix[near]]
    valley = np.minimum(ink(left), ink(right)) - np.minimum.reduce(
        [ink(left + (right - left) * t) for t in (0.25, 0.5, 0.75)]
    )
    return (valley > 0.16).mean() < 0.18 and (ink(q) < 0.1).mean() < (
        0.3 if loose else 0.15
    )


def combine(a, b, q, score):
    points = np.vstack((a.xy, b.xy))
    idx = cKDTree(points).query(q)[1]
    r = np.r_[a.r, b.r][idx]
    alpha = np.r_[a.a, b.a][idx]
    return Part(
        a.src,
        q,
        a.strength + b.strength,
        r,
        alpha,
        (a.core + b.core) / 2,
        strip=(a.src, b.src),
        confidence=score,
        fragments=(a.xy, b.xy),
    )


def consolidate(parts, ref, dist, *, mode, records):
    proposals = []
    retained_count = 0
    if mode in ("tails", "sparse"):
        retained = {id(p) for p in suppress(parts, ref, dist)[0]}
    for i, j, common in neighbors(parts, ref):
        a, b = parts[i], parts[j]
        score, q, _ = pair(a.xy, b.xy)
        record = dict(
            parts=[i, j],
            sources=[a.src, b.src],
            score=float(score),
            shared=int(common),
            status="filtered" if score < 0 else "low",
        )
        records.append(record)
        if score < 0.5 or len(q) < 2 or not np.isfinite(q).all():
            continue
        q = samples(q)
        if mode in ("tails", "sparse"):
            extension = len(q) - max(len(a.xy), len(b.xy))
            retained_count = sum(id(p) in retained for p in (a, b))
            if not retained_count or (
                retained_count < 2 and (extension < 10 or mode == "sparse")
            ):
                record["status"] = "contained"
                continue
        if mode != "local" and not safe(a, b, q, ref, mode == "sparse"):
            record["status"] = "geometry"
            continue
        record["status"] = "conflict"
        rank = score * common * (3 if mode == "tails" and retained_count == 2 else 1)
        proposals.append((rank, i, j, combine(a, b, q, score), record))
    paired = {}
    for _, i, j, p, record in sorted(proposals, reverse=True):
        if i in paired or j in paired:
            continue
        paired[i] = p
        paired[j] = None
        record["status"] = "combined"
    candidates = [paired.get(i, p) for i, p in enumerate(parts)]
    return suppress([p for p in candidates if p is not None], ref, dist)


def compare(job):
    k, tag = job
    records = []
    fit = partial(consolidate, mode=tag, records=records)
    run(
        k,
        tag,
        source="unjoined",
        output=folder,
        protect=pocket_guard(load(k, "unjoined").ref),
        defer=True,
        consolidate=fit,
    )
    (folder / f"{k}-{tag}-pairs.json").write_text(json.dumps(records))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode", choices=("local", "strips", "tails", "sparse", "all"), default="tails"
    )
    args = parser.parse_args()
    modes = (
        ("local", "strips", "tails", "sparse") if args.mode == "all" else (args.mode,)
    )
    compile_kernel()
    with ProcessPoolExecutor(6) as pool:
        list(pool.map(compare, [(k, tag) for k in keys for tag in modes]))
