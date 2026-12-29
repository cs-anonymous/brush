"""Structure-first cleanup and occlusion-aware fitting for the three B6A crops."""

from dataclasses import dataclass
from concurrent.futures import ProcessPoolExecutor
import json
import numpy as np
from scipy.ndimage import gaussian_filter1d, map_coordinates
from scipy.spatial import cKDTree
from scipy.interpolate import CubicSpline
import cv2
from brush_gauss import (
    b3,
    compile_kernel,
    decode,
    encode,
    Fit,
    grid,
    keys,
    out,
    overlap,
    scale,
)
from brush_budget import load

folder = out / "structure"


def unit(v):
    return v / np.maximum(1e-8, np.linalg.norm(v, axis=-1, keepdims=True))


def samples(x):
    """One sample per crop pixel, including both ends."""
    a = b3.arclength(x)
    z = np.linspace(0, a[-1], max(2, round(a[-1]) + 1))
    return np.column_stack([np.interp(z, a, v) for v in x.T])


def angles(x, step):
    i = np.arange(len(x))
    a = unit(x - x[(i - step).clip(0)])
    b = unit(x[(i + step).clip(max=len(x) - 1)] - x)
    return np.degrees(np.arccos(np.sum(a * b, axis=1).clip(-1, 1)))


@dataclass
class Part:
    src: int
    xy: np.ndarray
    strength: float
    r: np.ndarray
    a: np.ndarray
    core: float
    loop: bool = False
    strip: tuple[int, ...] = ()
    confidence: float = 0.0
    fragments: tuple[np.ndarray, ...] = ()

    @property
    def sources(self):
        return self.strip or (self.src,)

    def arrays(self, rev):
        sl = slice(None, None, -1 if rev else 1)
        return self.xy[sl], self.r[sl], self.a[sl]


def split(paths, gains, minlen, *, defer=False):
    """Split hooks before joining; measure length on each smooth piece."""
    for src, ((xy, t, r, a, c), gain) in enumerate(zip(paths, gains, strict=True), 1):
        if len(xy) < 2:
            continue
        x = samples(b3.curve(xy / scale) * scale)
        if len(x) <= minlen:
            continue
        # A small U can describe a pupil or fingertip. Protect one smooth
        # sweep around an area, not a scribble that doubles back on itself.
        size = len(x) - 1
        if size >= 24 and np.linalg.norm(x[-1] - x[0]) < 0.59 * size:
            heading = np.unwrap(np.arctan2(*directions(x, 4).T[::-1]))
            turn = abs(heading[-1] - heading[0])
            area = cv2.contourArea(x.astype("f"))
            if (
                gain > 1.4 * size
                and 1.85 < turn < 6.6
                and (turn < 3.34 or np.linalg.norm(x[-1] - x[0]) < 0.17 * size)
                and abs(np.diff(heading)).sum() < turn + 1.45
                and area > 0.045 * size**2
            ):
                z = np.linspace(0, 1, len(x))
                yield Part(
                    src, x, gain, np.interp(z, t, r), np.interp(z, t, a), c, True
                )
                continue
        turn = np.maximum(angles(x, 5), angles(x, 9) * 0.91)
        cuts = [0, len(x) - 1]
        for i in np.argsort(-turn):
            if turn[i] < 65:
                break
            if min(abs(int(i) - j) for j in cuts) >= 4:
                cuts.append(int(i))
        cuts.sort()
        for i, j in zip(cuts, cuts[1:]):
            if j - i < minlen:
                continue
            # Trim a short deflected tip before estimating its continuation.
            for reverse in (False, True):
                q = x[i : j + 1]
                if reverse:
                    q = q[::-1]
                if len(q) > 24 and unit(q[0] - q[6]) @ unit(q[6] - q[22]) < 0.81:
                    if reverse:
                        j -= 6
                    else:
                        i += 6
            if j - i < minlen:
                continue
            q = x[i : j + 1]
            s = np.linspace(i, j, len(q)) / (len(x) - 1)
            strength = gain * (j - i) / (len(x) - 1)
            # A weak long trace can still be a structural continuation.
            if strength < 12 or (not defer and j - i < 46 and strength < 27):
                continue
            if np.linalg.norm(q[-1] - q[0]) < 0.56 * (j - i) and j - i < 52:
                continue
            yield Part(src, q, strength, np.interp(s, t, r), np.interp(s, t, a), c)


def directions(x, step=5):
    i = np.arange(len(x))
    return unit(x[(i + step).clip(max=len(x) - 1)] - x[(i - step).clip(0)])


def collision(x, y, ref, dist):
    """Co-directed, close, with no clear paper valley across the two ridges."""
    dx = directions(x)
    dy = directions(y)
    d, ix = cKDTree(y).query(x)
    near = (d < dist) & (abs((dx * dy[ix]).sum(1)) > 0.91)
    if not near.any():
        return near
    a = x[near]
    b = y[ix[near]]

    def ink(q):
        return 1 - map_coordinates(ref, (q - 0.5).T[::-1], order=1, mode="nearest")

    valley = np.minimum(ink(a), ink(b)) - np.minimum.reduce(
        [ink(a + (b - a) * t) for t in [0.33, 0.5, 0.67]]
    )
    near[near] = valley < 0.16
    return near


def suppress(parts, ref, dist):
    ordered = sorted(parts, key=lambda p: -(len(p.xy) + 0.28 * p.strength))
    keep = []
    removed = []
    for p in ordered:
        x = p.xy
        lo = x.min(0) - dist
        hi = x.max(0) + dist
        mask = np.zeros(len(x), bool)
        for a, b, q in keep:
            if (a > hi).any() or (b < lo).any():
                continue
            mask |= collision(x, q.xy, ref, dist)
        if mask.mean() > 0.58 or (mask.mean() > 0.38 and len(x) < 52):
            removed.append(p.src)
            continue
        keep.append((x.min(0), x.max(0), p))
    return [p for _, _, p in keep], removed


def tangent(x):
    # Secants toward the endpoint over several scales damp small hooks.
    z = x[np.minimum([9, 17, 29], len(x) - 1)]
    return unit(np.mean(unit(x[0] - z), axis=0))


def candidates(parts):
    ends = []
    cloud = []
    for i, p in enumerate(parts):
        for x in (p.xy, p.xy[::-1]):
            ends.append((x[0], tangent(x)))
        cloud.extend((q, d, i) for q, d in zip(p.xy, directions(p.xy)))
    loc, dirs, owner = map(np.array, zip(*cloud))
    tree = cKDTree(loc)
    options = []
    for u, v in sorted(cKDTree([x for x, _ in ends]).query_pairs(68)):
        i, j = u // 2, v // 2
        if (
            i == j
            or parts[i].loop
            or parts[j].loop
            or not set(parts[i].sources).isdisjoint(parts[j].sources)
        ):
            continue
        x, d = ends[u]
        y, e = ends[v]
        length = np.linalg.norm(y - x)
        if d @ e > -0.90 or length > 0.88 * min(len(parts[i].xy), len(parts[j].xy)) + 5:
            continue
        forward = unit(d - e)
        advance = (y - x) @ forward
        miss = abs((y - x) @ np.array([-forward[1], forward[0]]))
        if advance < -1.5 or miss > 1.75 + 0.12 * length:
            continue
        if length > 5 and min((y - x) @ d, (x - y) @ e) < 0.84 * length:
            continue
        # A long blank gap needs evidence of a transverse occluding stroke.
        cross = False
        if length > 5:
            probes = np.linspace(x, y, int(length) + 1)
            ids = np.array(
                sorted(set().union(*tree.query_ball_point(probes, 2.8))), int
            )
            cross = np.any(
                (owner[ids] != i)
                & (owner[ids] != j)
                & (abs(dirs[ids] @ forward) < 0.78)
            )
            if length > 9 and not cross:
                continue
        score = length * 0.045 + 10 * (1 + d @ e) + miss / (1 + 0.06 * length)
        if score > 4.25:
            continue
        options.append((score, u, v, float(length), bool(cross)))
    return sorted(options)


def select_links(parts, options):
    # One match per end, no cycles or forced completion of a budget.
    parent = list(range(len(parts)))

    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i

    mate = {}
    for _, u, v, length, cross in options:
        a, b = root(u // 2), root(v // 2)
        if a == b or u in mate or v in mate:
            continue
        parent[a] = b
        mate[u] = (v, length, cross)
        mate[v] = (u, length, cross)
    return mate


def links(parts):
    return select_links(parts, candidates(parts))


def chains(parts, mate):
    seen = set()
    for u in range(2 * len(parts)):
        if u in mate or u // 2 in seen:
            continue
        seq = []
        while True:
            seen.add(u // 2)
            seq.append((parts[u // 2], u % 2))
            if (u ^ 1) not in mate:
                break
            u = mate[u ^ 1][0]
        yield seq
    assert len(seen) == len(parts)


def simplify(x, tol):
    # The displacement limit applies to each axis.
    q = gaussian_filter1d(x, 1.35, axis=0, mode="nearest")
    q[[0, -1]] = x[[0, -1]]
    take = [0, len(q) - 1]
    while True:
        choices = []
        for i, j in zip(take, take[1:]):
            delta = q[j] - q[i]
            if abs(delta).max() > 64:
                choices.append((i + j) // 2)
            elif j > i + 1:
                v = q[i : j + 1] - q[i]
                proj = np.clip((v @ delta) / max(delta @ delta, 1e-8), 0, 1)
                err = np.linalg.norm(v - proj[:, None] * delta, axis=1)
                if j - i > 8:
                    err[:4] = 0
                    err[-4:] = 0
                    if err.max() > tol:
                        choices.append(i + int(err.argmax()))
        if not choices:
            # A polyline can be close while its natural spline overshoots.
            # Restore a point only where that actual interpolant strays.
            a = b3.arclength(q[take])
            pred = CubicSpline(a, q[take], bc_type="natural")(
                np.interp(np.arange(len(x)), take, a)
            )
            err = np.linalg.norm(q - pred, axis=1)
            for i in take:
                err[max(0, i - 4) : i + 5] = 0
            if err.max() <= tol:
                return q[take]
            choices.append(int(err.argmax()))
        take = sorted(take + choices)


def assemble(seq, tol, ref):
    points = []
    hidden = []
    widths = []
    xy = []
    for p, rev in seq:
        x, r, a = p.arrays(rev)
        anchors = simplify(x, tol)
        if points:
            length = np.linalg.norm(anchors[0] - points[-1])
            probe = np.linspace(anchors[0], points[-1], 13)
            density = 1 - map_coordinates(
                ref, (probe - 0.5).T[::-1], order=1, mode="nearest"
            )
            if length <= 5 or (
                length <= 11 and density.mean() > 0.52 and density.min() > 0.24
            ):
                points[-1] = (anchors[0] + points[-1]) / 2
                anchors = anchors[1:]
            else:
                hidden.append(len(points) - 1)
        points.extend(anchors)
        widths.extend(zip(r, a))
        xy.extend(x)
    pts = np.rint(np.array(points) / grid) * grid
    assert (
        np.all(np.diff(pts, axis=0).any(1))
        and np.max(abs(np.diff(pts, axis=0))) <= 260 * grid + 1e-6
    )
    d = b3.arclength(np.array(xy))
    ts = np.rint(np.linspace(0, 50, min(7, 2 + int(d[-1] / 14)))) / 50
    rv, av = [np.interp(ts, d / d[-1], v) for v in np.array(widths).T]
    core = np.average([p.core for p, _ in seq], weights=[len(p.xy) for p, _ in seq])
    return (pts, ts, rv, av, core), hidden


class MaskedFit(Fit):
    def __init__(self, paths, ref, gaps):
        import ctypes

        super().__init__(paths, ref)
        self.fixed = np.zeros(len(self.p), bool)
        self.hidden = np.zeros(len(self.p), np.uint8)
        for (i, n, _), indices in zip(self.layout, gaps, strict=True):
            for j in indices:
                assert 0 < j < n - 2
                self.hidden[i + j] = 1
                self.fixed[i + j : i + j + 2] = True
        self.masked = ctypes.CDLL(str(out / "model.so")).render_masked
        self.masked.restype = None
        self.masked.argtypes = self.model.argtypes + [ctypes.c_void_p]

    def render(self, eps=0.03, bias=0):
        self.grad.fill(0)
        self.masked(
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
            self.hidden.ctypes.data,
        )
        # Regularize displacement and lock the ends of each cut.
        self.grad[:, :2] += 0.48 * (self.p[:, :2] - self.init[:, :2])
        self.grad[self.fixed, :2] = 0

    def polish(self, *args):
        raise ValueError("The unmasked coordinate search would move the cuts")


def pack(paths, gaps):
    import struct

    text, style = encode(paths)
    records = [(i, j) for i, js in enumerate(gaps) for j in js]
    return text, b"BGa2" + struct.pack("<H", len(records)) + b"".join(
        struct.pack("<HH", *ij) for ij in records
    ) + style[4:]


def unpack(text, style):
    import struct

    assert style[:4] == b"BGa2"
    n = struct.unpack_from("<H", style, 4)[0]
    paths = list(decode(text, b"BGa1" + style[6 + 4 * n :]))
    gaps = [[] for _ in paths]
    for i, j in struct.iter_unpack("<HH", style[6 : 6 + 4 * n]):
        assert 0 < j < len(paths[i][0]) - 2 and j not in gaps[i]
        gaps[i].append(j)
    return paths, gaps


def closes_shape(p, parts):
    """Two short arcs may outline a small shape even when each is weak."""
    if p.loop:
        return True
    x = p.xy
    # Require the fragment itself to describe an arc. A straight sliver
    # between two nearby ridges is a poor reason to preserve both.
    if cv2.contourArea(x.astype("f")) < 0.03 * (len(x) - 1) ** 2:
        return False
    for other in parts:
        if other is p:
            continue
        y = other.xy
        d = np.linalg.norm(x[[0, -1], None] - y, axis=2)
        near = d.min(axis=1)
        if near.min() > 5 or near.max() > 14:
            continue
        i, j = d.argmin(axis=1)
        if abs(i - j) < 0.5 * len(x):
            continue
        boundary = np.vstack([x, y[min(i, j) : max(i, j) + 1][:: 1 if i > j else -1]])
        if cv2.contourArea(boundary.astype("f")) > 0.125 * (len(x) - 1) ** 2:
            return True
    return False


def run(
    k,
    tag="structure",
    minlen=38,
    dist=6,
    tol=1.04,
    *,
    source="full",
    output=folder,
    matcher=links,
    protect=None,
    defer=False,
    consolidate=suppress,
):
    output.mkdir(exist_ok=True)
    f = load(k, source)
    raw = list(split(f.paths(), f.gain, 8 if defer else 17, defer=defer))
    kept, duplicates = consolidate(raw, f.ref, dist)
    groups = []
    for seq in chains(kept, matcher(kept)):
        size = sum(len(p.xy) - 1 for p, _ in seq)
        # Intact short, high-contrast contours survive. A connected fragment
        # earns its place on the strength of the entire continuation.
        if size < minlen:
            if (
                size < 24
                or len(seq) > 1
                or not (
                    closes_shape(seq[0][0], kept) or (protect and protect(seq[0][0]))
                )
            ):
                continue
        if len(seq) == 1:
            p = seq[0][0]
            if size < 52 and p.strength < 0.97 * size:
                continue
            if size < 42 and p.strength < 1.38 * size:
                continue
        groups.append(seq)
    paths, gaps = zip(*(assemble(seq, tol, f.ref) for seq in groups))
    origins = [[src for p, _ in seq for src in p.sources] for seq in groups]
    g = MaskedFit(paths, f.ref, gaps)
    g.optimize(55, 0.72, 0.04)
    g.p[:, :2] = np.clip(g.p[:, :2], g.init[:, :2] - 1.2, g.init[:, :2] + 1.2)
    # Penalize local oscillations without pulling the centerline off the ink.
    for (i, n, _), (pts, *_) in zip(g.layout, g.paths()):
        if n < 3:
            continue
        u, v = pts[:-2], pts[2:]
        straight = (u + v) / 2
        a = unit(pts[1:-1] - u)
        b = unit(v - pts[1:-1])
        loss = np.sum(a * b, axis=1)
        move = straight - pts[1:-1]
        move -= np.sum(move * unit(v - u), axis=1)[:, None] * unit(v - u)
        w = np.where(loss > 0.65, 0.12, 0)
        pts[1:-1] += np.clip(w[:, None] * move, -0.25, 0.25)
    g.p[g.fixed, :2] = g.init[g.fixed, :2]
    g.snap()
    for (i, n, _), (pts, *_) in zip(g.layout, g.paths()):
        delta = np.diff(pts, axis=0)
        if (np.linalg.norm(delta, axis=1) < 1.6).any() or abs(
            delta
        ).max() > 260 * grid + 1e-6:
            pts[:] = g.init[i : i + n, :2]
    # Remove redundant anchors, including points that only matched a
    # subpixel wobble. Neither endpoint of an occluded span may disappear.
    reduced = []
    for (pts, *style), cuts in zip(g.paths(), gaps, strict=True):

        def signature(q):
            sample = b3.curve(q / scale) * scale
            arc = b3.arclength(sample)
            return np.array(
                [np.interp(probes * arc[-1], arc, axis) for axis in sample.T]
            )

        probes = np.linspace(0, 1, 1 + round(b3.arclength(pts)[-1]))
        target = signature(pts)
        for j in range(len(pts) - 2, 0, -1):
            if j in cuts or j - 1 in cuts:
                continue
            d = pts[j - 1] - pts[j + 1]
            if np.linalg.norm(d) < 2 or np.max(abs(d)) > 260 * grid + 1e-6:
                continue
            q = np.delete(pts, j, axis=0)
            if np.linalg.norm(signature(q) - target, axis=0).max() <= 0.36:
                pts = q
                cuts[:] = [v - int(v > j) for v in cuts]
        reduced.append((pts, *style))
    # Refit only pressure and opacity after snapping the centerline.
    g = MaskedFit(reduced, f.ref, gaps)
    g.fixed[:] = True
    g.optimize(26, 0.52, 0.04)
    g.snap()
    text, style = pack(g.paths(), gaps)
    paths, gaps = unpack(text, style)
    assert pack(paths, gaps) == (text, style)
    h = MaskedFit(paths, f.ref, gaps)
    h.render()
    im = np.rint(h.blank * 255).astype("uint8")
    dest = output / f"{k}-{tag}"
    dest.with_suffix(".brush").write_text(text)
    dest.with_suffix(".paint").write_bytes(style)
    meta = dict(origins=origins, duplicate_sources=duplicates, parts=len(raw))
    if consolidate is not suppress:
        meta["strips"] = [
            [
                dict(
                    ids=p.strip,
                    score=p.confidence,
                    fragments=[q.round(2).tolist() for q in p.fragments],
                )
                for p, _ in seq
                if p.strip
            ]
            for seq in groups
        ]
    dest.with_suffix(".json").write_text(json.dumps(meta))
    cv2.imwrite(str(dest.with_suffix(".png")), im)
    print(
        k,
        tag,
        len(raw),
        len(duplicates),
        len(paths),
        sum(map(len, gaps)),
        sum(len(p[0]) for p in paths),
        overlap(f.ref * 255, im),
        flush=True,
    )


def structure_stats(paths, gaps, k, ref):
    """Measure the visible centerlines only, with fixed criteria for all variants."""
    from splat_study import eyes

    pieces = []
    short = eye_short = eye_strokes = sharp_turns = 0
    for (x, *_), cuts in zip(paths, gaps, strict=True):
        line = b3.curve(x / scale) * scale
        steps = np.maximum(
            3, np.ceil(np.linalg.norm(np.diff(x / scale, axis=0), axis=1) / 0.7)
        ).astype(int)
        at = np.r_[0, steps.cumsum()]
        length = 0
        start = 0
        inside = False
        for stop in [*cuts, len(x) - 1]:
            q = line[at[start] : at[stop] + 1]
            start = stop + 1
            if len(q) < 2:
                continue
            length += b3.arclength(q)[-1]
            s = samples(q)
            if len(s) > 12 and angles(s, 6)[6:-6].max() > 75:
                sharp_turns += 1
            if ((abs(s - eyes[k]) < [110, 72]).all(axis=1)).any():
                inside = True
            pieces.append((s.min(0), s.max(0), s))
        short += int(length < 35)
        eye_strokes += int(inside)
        eye_short += int(inside and length < 35)
    count = total = 0
    for i, (a, b, x) in enumerate(pieces):
        mask = np.zeros(len(x), bool)
        for j, (lo, hi, y) in enumerate(pieces):
            if i == j or (a > hi + 5).any() or (b < lo - 5).any():
                continue
            mask |= collision(x, y, ref, 5)
        count += int(mask.sum())
        total += len(x)
    return dict(
        short=short,
        eye_strokes=eye_strokes,
        eye_short=eye_short,
        sharp_runs=sharp_turns,
        parallel_samples=count,
        visible_samples=total,
    )


if __name__ == "__main__":
    compile_kernel()
    with ProcessPoolExecutor(3) as pool:
        jobs = [
            pool.submit(run, k, *args)
            for args in [("structure", 38, 6, 1.04), ("detail", 24, 4.8, 1.0)]
            for k in keys
        ]
        for job in jobs:
            job.result()
