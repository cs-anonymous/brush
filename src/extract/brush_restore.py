"""Constrained fitting on the quantized Brush grid with occlusions."""

import ctypes as ct
import json
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import cv2
from brush_gauss import keys, grid, compile_kernel, out, overlap, b3
from brush_structure import (
    split,
    chains,
    links,
    assemble,
    MaskedFit,
    structure_stats,
    pack,
    unpack,
)
from brush_budget import load
from splat_study import eyes

folder = out / "restore"


def polish(f, toll, passes, width=-1):
    fn = ct.CDLL(str(out / "model.so")).polish_masked
    fn.restype = None
    fn.argtypes = (
        [ct.c_int]
        + [ct.c_void_p] * 5
        + [ct.c_double, ct.c_int, ct.c_int, ct.c_void_p, ct.c_double]
    )
    f.render()
    fn(
        len(f.layout),
        *(a.ctypes.data for a in (f.layout, f.p, f.pos, f.ref, f.blank)),
        toll,
        passes,
        1,
        f.hidden.ctypes.data,
        width,
    )
    gaps = [np.flatnonzero(f.hidden[i : i + n - 1]).tolist() for i, n, _ in f.layout]
    g = MaskedFit(f.paths(), f.ref, gaps)
    g.render()
    return g, gaps


def valid(xy):
    delta = np.diff(xy, axis=0)
    return (
        np.linalg.norm(delta, axis=1).min() >= 1.5
        and abs(delta).max() <= 260 * grid + 1e-6
    )


def refine(f, steps, rate):
    f.optimize(steps, rate, 0.096)
    f.snap()
    for (i, n, _), (xy, *_) in zip(f.layout, f.paths()):
        if not valid(xy):
            xy[:] = f.init[i : i + n, :2]
    f.render()


def start(parts, ref):
    seq = list(chains(parts, links(parts)))
    paths, gaps = zip(*(assemble(s, 0.76, ref) for s in seq))
    g = MaskedFit(paths, ref, gaps)
    refine(g, 58, 0.95)
    return g, gaps, seq


def compress(g, gaps, seq, toll, price):
    weights = np.array([len(xy) for xy, *_ in g.paths()])
    sizes = np.array([b3.arclength(xy)[-1] for xy, *_ in g.paths()])
    keep = g.gain >= price + 1.8 * (weights - 2) + np.maximum(0, 30 - sizes) * 0.55
    idx = np.flatnonzero(keep)
    seq = [seq[i] for i in idx]
    gaps = [gaps[i] for i in idx]
    f = MaskedFit(g.paths(keep), g.ref, gaps)
    f, gaps = polish(f, toll, 0)
    refine(f, 40, 0.76)
    f, gaps = polish(f, toll * 0.6, 2)
    return f, gaps, seq


def stats(k, tag, g, gaps):
    paths = g.paths()
    ref = np.rint(g.ref * 255)
    img = np.rint(g.blank * 255).astype("uint8")
    x, y = eyes[k]
    roi = np.s_[y - 72 : y + 72, x - 110 : x + 110]
    info = structure_stats(paths, gaps, k, g.ref)
    print(
        "RESULT",
        k,
        tag,
        len(paths),
        sum(len(p[0]) for p in paths),
        sum(map(len, gaps)),
        info["short"],
        info["sharp_runs"],
        round(info["parallel_samples"] / info["visible_samples"], 3),
        overlap(ref, img),
        overlap(ref[roi], img[roi]),
        flush=True,
    )


def proposals(parts, ref, *, strict=True):
    from brush_strips import neighbors, safe, combine
    from brush_structure import samples
    from strips import secondary, pair
    from brush_gauss import Fit
    from brush_budget import evaluate

    options = []
    for i, j, n in neighbors(parts, ref):
        a, b = parts[i], parts[j]
        score, q, _ = pair(a.xy, b.xy)
        if (
            score >= 0.5
            and len(q) > 1
            and np.isfinite(q).all()
            and safe(a, b, samples(q), ref)
        ):
            options.append((score * n, i, j, score))
    used = set()
    seeds = []
    adj = {}
    trials = {}
    for rank, i, j, score in sorted(options, reverse=True):
        if i not in used and j not in used:
            seeds.append((i, j))
            used.update((i, j))
        adj.setdefault(i, set()).add(j)
        adj.setdefault(j, set()).add(i)
        trials[i, j] = rank
    if not seeds:
        return []
    seen = set()
    for rank, i, j, _ in sorted(options, reverse=True):
        for t in sorted((adj[i] | adj[j]) - {i, j}):
            key = frozenset((i, j, t))
            if key in seen or len({parts[index].src for index in key}) < 3:
                continue
            seen.add(key)
            trials[i, j, t] = rank
    scored = secondary([p.xy for p in parts], seeds, trials, strict=strict)
    if not scored:
        return []
    print(
        "second",
        len(options),
        len(seeds),
        len(scored),
        sum(s >= 0.5 for s, _, _ in scored),
        flush=True,
    )
    selected = []
    for ids, (score, q, features) in zip(trials, scored, strict=True):
        if score < 0.5 or len(q) < 2 or not np.isfinite(q).all():
            continue
        assert len(features) == 33
        q = samples(q)
        a, b = (parts[j] for j in ids[:2])
        if len(ids) == 3:
            _, base, _ = pair(a.xy, b.xy)
            a = combine(a, b, samples(base), score)
            b = parts[ids[-1]]
            if not safe(a, b, q, ref):
                continue
        joint = combine(a, b, q, score)
        joint.strip = tuple(parts[i].src for i in ids)
        joint.fragments = tuple(parts[i].xy for i in ids)
        selected.append((ids, joint, trials[ids]))

    def path(p):
        return assemble([(p, False)], 0.76, ref)[0]

    if not selected:
        return []
    base = Fit([path(p) for p in parts], ref)
    refine(base, 28, 0.7)
    loss = evaluate(base, [(ids, path(p)) for ids, p, _ in selected], 40).gain
    return [
        (ids, p, rank, float(delta))
        for (ids, p, rank), delta in zip(selected, loss, strict=True)
    ]


def merge(parts, options, cost):
    choices = []
    for ids, p, rank, delta in options:
        value = (len(ids) - 1) * cost + 0.12 * rank - delta
        if value > 0:
            choices.append((value, ids, p))
    replace = {}
    for _, ids, p in sorted(choices, reverse=True):
        if any(i in replace for i in ids):
            continue
        replace.update(dict.fromkeys(ids))
        replace[ids[0]] = p
    return [q for i, p in enumerate(parts) if (q := replace.get(i, p)) is not None]


def recover(k, raw, opts, ref, dist, toll, price, cost, width, focus=1.45):
    from brush_structure import suppress
    from brush_budget import centers, expand

    parts = suppress(merge(raw, opts, cost), ref, dist)[0]
    g, gaps, seq = start(parts, ref)
    for j, (x, *_) in enumerate(g.paths()):
        if any(((abs(x - c) < [127, 85]).all(1)).any() for c in centers[k]):
            g.gain[j] *= focus
    f, gaps, seq = compress(g, gaps, seq, toll, price)
    # Give short and variable lines a chance to use extra pressure samples.
    f = MaskedFit(list(expand(f.paths())), ref, gaps)
    refine(f, 46, 0.58)
    f, gaps = polish(f, -1, 2, width)
    f, gaps = polish(f, -1, 2)
    return f, gaps, seq


def relax(x, cuts):
    """Round off remaining tight bends by the smallest feasible grid moves."""
    from brush_structure import angles, samples, scale

    # Target 74° on the sampled curve and 119° between anchor chords.
    def turn(q):
        s = samples(b3.curve(q / scale) * scale)
        return max(
            angles(s, 6)[6:-6].max(initial=0),
            angles(q, 1)[1:-1].max(initial=0) * (74 / 119),
        )

    locked = {i for j in cuts for i in (j, j + 1)}
    original = x.copy()
    for _ in range(24):
        best = turn(x)
        if best <= 74:
            break
        winner = None
        for j in range(len(x)):
            if j in locked:
                continue
            for d in np.ndindex(3, 3):
                q = x.copy()
                q[j] += (np.array(d) - 1) * grid
                if not valid(q):
                    continue
                t = turn(q)
                if t < best - 1e-6:
                    winner = q
                    best = t
        if winner is None:
            break
        x[:] = winner
    # Once feasible, move the anchors back towards the fitted ink as far
    # as the bend limits allow. A rejected step need not block other axes.
    if not np.array_equal(x, original):
        for _ in range(24):
            moved = False
            for j, axis in np.argwhere(abs(x - original) > grid * 0.5):
                q = x.copy()
                q[j, axis] += grid * np.sign(original[j, axis] - q[j, axis])
                if not valid(q):
                    continue
                if turn(q) <= 74:
                    x[:] = q
                    moved = True
            if not moved:
                break


def finish(k, fit, gaps, seq, toll, width, minimum):
    from brush_budget import centers

    # Freeze eye detail while pruning the background.
    fixed = {}
    indices = []
    paths = fit.paths()
    for j, (x, *_) in enumerate(paths):
        if any(((abs(x - c) < [127, 85]).all(1)).any() for c in centers[k]):
            fixed[len(indices)] = (paths[j], gaps[j])
        elif fit.gain[j] < minimum:
            continue
        indices.append(j)
    seq = [seq[i] for i in indices]
    f = MaskedFit([paths[j] for j in indices], fit.ref, [gaps[j] for j in indices])
    f, gaps = polish(f, toll, 2, width)
    paths = f.paths()
    for i, (p, cuts) in fixed.items():
        paths[i], gaps[i] = p, cuts
    for (x, *_), cuts in zip(paths, gaps, strict=True):
        relax(x, cuts)
    f = MaskedFit(paths, fit.ref, gaps)
    f.render()
    return f, gaps, seq


def save(k, fit, gaps, seq):
    text, style = pack(fit.paths(), gaps)
    paths, cuts = unpack(text, style)
    assert pack(paths, cuts) == (text, style)
    final = MaskedFit(paths, fit.ref, cuts)
    final.render()
    stats(k, "restore", final, cuts)
    img = np.rint(final.blank * 255).astype("uint8")
    assert overlap(np.rint(final.ref * 255), img) > 0.9
    meta = dict(
        origins=[[src for p, _ in group for src in p.sources] for group in seq],
        strips=[
            [
                dict(
                    ids=p.strip,
                    score=p.confidence,
                    fragments=[q.round(2).tolist() for q in p.fragments],
                )
                for p, _ in group
                if p.strip
            ]
            for group in seq
        ],
    )
    dest = folder / f"{k}-restore"
    dest.with_suffix(".brush").write_text(text)
    dest.with_suffix(".paint").write_bytes(style)
    dest.with_suffix(".json").write_text(json.dumps(meta))
    if not cv2.imwrite(str(dest.with_suffix(".png")), img):
        raise OSError(f"Could not write {dest}.png")


def run(k):
    initial = load(k, "unjoined")
    raw = list(split(initial.paths(), initial.gain, 8, defer=True))
    options = proposals(raw, initial.ref)
    config, last = settings[k]
    fit, gaps, seq = recover(k, raw, options, initial.ref, *config)
    paths, gaps = unpack(*pack(fit.paths(), gaps))
    g = MaskedFit(paths, fit.ref, gaps)
    g.render()
    save(k, *finish(k, g, gaps, seq, *last))


# Per-crop calibration from a parameter sweep. First pass: suppression radius,
# anchor cost, stroke cost, merge credit, pressure cost, eye weight.
# Last pass: anchor cost, pressure cost, minimum remaining stroke gain.
settings = {
    "8755417": ((2.7, 15, 40, 22, 2, 1.45), (6, 1, 28)),
    "8659492": ((4.5, 33, 61, 35, 4, 1.8), (30, 6, 105)),
    "9246148": ((3, 8, 29, 22, 1.5, 1.8), (12, 3, 37)),
}

if __name__ == "__main__":
    folder.mkdir(parents=True, exist_ok=True)
    compile_kernel()
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(run, keys))
