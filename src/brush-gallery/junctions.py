"""Conservative reassignment of two B6A paths meeting at a T or X."""

import numpy as np
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter1d
from compress import b3, b6, alpha, experiment
from fair_ink import anchors


def resample(p):
    d = b3.arclength(p[:, :2])
    t = np.linspace(0, d[-1], int(np.ceil(d[-1])) + 1)
    return np.stack([np.interp(t, d, a) for a in p.T], axis=1)


def contacts(paths):
    # One closest contact per pair. Skip paths that meet in several places.
    offsets = np.r_[0, np.cumsum(list(map(len, paths)))]
    ids = np.repeat(np.arange(len(paths)), np.diff(offsets))
    xy = np.vstack(paths)[:, :2]
    a, b = cKDTree(xy).query_pairs(1.65, output_type="ndarray").T
    valid = ids[a] != ids[b]
    a, b = a[valid], b[valid]
    pair = ids[a] * len(paths) + ids[b]
    order = np.lexsort((np.sum((xy[a] - xy[b]) ** 2, axis=1), pair))
    for group in np.split(order, np.where(np.diff(pair[order]))[0] + 1):
        if not len(group):
            continue
        j = group[0]
        if len(group) > 34 or max(np.ptp(a[group]), np.ptp(b[group])) > 8:
            continue
        i, k = int(ids[a[j]]), int(ids[b[j]])
        yield i, k, int(a[j] - offsets[i]), int(b[j] - offsets[k])


def arms(p, i):
    if len(p) < 8:
        return []
    if i <= 1:
        return [p]
    if i >= len(p) - 2:
        return [p[::-1]]
    if min(i, len(p) - 1 - i) < 6:
        return []
    return [p[i::-1], p[i:]]


def unit(d):
    return d / max(np.linalg.norm(d), 1e-8)


def match(a, b):
    # Local and longer tangents must both favour the same continuation.
    def turn(t):
        x, y = [unit(p[min(len(p) - 1, t), :2] - p[1, :2]) for p in (a, b)]
        return float(np.degrees(np.arccos(np.clip(-x @ y, -1, 1))))

    wa, wb = [np.median(p[2:7, 2]) for p in (a, b)]
    angle = 0.6 * turn(6) + 0.4 * turn(11)
    return angle, angle + 19 * abs(np.log((wa + 0.25) / (wb + 0.25)))


def choose(left, right):
    if not left or not right:
        return
    if len(left) < len(right):
        left, right = right, left
    arms = left + right
    if len(arms) == 2:
        angle, cost = match(*arms)
        gap = np.linalg.norm(arms[0][0, :2] - arms[1][0, :2])
        if cost < 22 and angle < 16 and gap < 1.15:
            return 22 - cost, [(0, 1)], arms, angle, angle
        return
    combos = (
        [[(0, 1), (2, 3)], [(0, 2), (1, 3)], [(0, 3), (1, 2)]]
        if len(arms) == 4
        else [[(0, 1)], [(0, 2)], [(1, 2)]]
    )

    def score(pairs):
        turns, costs = zip(*(match(arms[a], arms[b]) for a, b in pairs))
        return sum(costs), max(turns), np.mean(turns)

    before, _, old_angle = score(combos[0])
    choices = sorted((score(c), c) for c in combos[1:])
    (after, worst, new_angle), pairs = choices[0]
    margin = min(before, choices[1][0][0]) - after
    if worst < 41 and margin > 20 and old_angle - new_angle > 29:
        return before - after, pairs, arms, old_angle, new_angle


def join(a, b, center):
    # Interpolate the short occluded span with the two outer tangents.
    n = 3
    x, y = a[n], b[n]
    u = unit(x[:2] - a[n + 3, :2])
    v = unit(b[n + 3, :2] - y[:2])
    t = np.linspace(0, 1, 2 * n + 1)[:, None]
    length = np.linalg.norm(x[:2] - y[:2])
    xy = (
        (1 - t) ** 3 * x[:2]
        + 3 * (1 - t) ** 2 * t * (x[:2] + u * length / 3)
        + 3 * (1 - t) * t * t * (y[:2] - v * length / 3)
        + t**3 * y[:2]
    )
    # Keep both paths close to the same crossing, without pulling them into a knot.
    xy += 4 * t * (1 - t) * 0.65 * (center - xy[n])
    w = x[2] * (1 - t) + y[2] * t
    return np.vstack([a[:n:-1], np.column_stack([xy, w]), b[n + 1 :]])


def encode(p):
    q = anchors(p[:, :2], 0.31)
    if len(q) < 2:
        return None
    d = b3.arclength(p[:, :2])
    w = np.interp(np.linspace(0, d[-1], 101), d, p[:, 2])
    w = gaussian_filter1d(w, 0.7, mode="nearest").clip(0.0625, 9.375)
    t, width = experiment.fit(w, d[-1], max(len(q), 5))
    return alpha.encode(experiment.widths(t, width, 32)) + "\t" + b6.geometry(q, 26)


def profiles(code):
    return [resample(p) for _, p in b6.decode(alpha.convert(code, True))]


def mismatch(curves, ink):
    # Subpixel coverage of the two candidate strokes, measured against the
    # guide. Compare on their union so third-party ink cancels in the score.
    import cv2

    points = np.vstack(curves)
    x, y = np.maximum(0, np.floor(points[:, :2].min(0) - 6).astype(int))
    u, v = np.minimum(ink.shape[::-1], np.ceil(points[:, :2].max(0) + 6).astype(int))
    if u <= x or v <= y:
        return np.inf
    alpha_map = np.zeros(((v - y) * 4, (u - x) * 4), np.uint8)
    theta = np.arange(12) * np.pi / 6
    unit = np.column_stack([np.cos(theta), np.sin(theta)])
    for path in curves:
        rings = np.rint(
            (
                (path[:, None, :2] - [x, y]) * 4
                - 0.5
                + unit * np.maximum(0.1, 2 * path[:, None, 2:] - 0.5)
            )
            * 16
        ).astype("i")
        for j in range(len(path) - 1):
            cv2.fillConvexPoly(
                alpha_map, cv2.convexHull(rings[j : j + 2].reshape(-1, 2)), 255, shift=4
            )
    pred = cv2.resize(alpha_map, (u - x, v - y), interpolation=cv2.INTER_AREA) / 255
    return (np.abs(pred - ink[y:v, x:u]) - ink[y:v, x:u]).sum()


def measured_angle(path, center):
    k = np.linalg.norm(path[:, :2] - center, axis=1).argmin()
    if min(k, len(path) - 1 - k) < 5:
        return 180.0
    return match(path[k::-1], path[k:])[0]


def reconnect(code, ink=None):
    paths = profiles(code)
    header, columns, *lines = code.splitlines()
    proposals = []
    for i, j, x, y in contacts(paths):
        a, b = paths[i], paths[j]
        decision = choose(arms(a, x), arms(b, y))
        if decision:
            center = (a[x, :2] + b[y, :2]) / 2
            proposals.append((decision[0], i, j, center, decision))
    events = []
    used = set()
    for _, i, j, center, (_, pairs, arms_, before, after) in sorted(
        proposals, key=lambda p: -p[0]
    ):
        if i in used or j in used:
            continue
        if ink is not None:
            x, y = np.rint(center).astype(int)
            if (
                not (1 <= x < 959 and 1 <= y < 959)
                or ink[y - 1 : y + 2, x - 1 : x + 2].max() < 0.30
            ):
                continue
        pieces = [join(arms_[a], arms_[b], center) for a, b in pairs]
        rest = set(range(len(arms_))) - {k for pair in pairs for k in pair}
        if rest:
            branch = arms_[rest.pop()].copy()
            branch[0, :2] = center
            pieces.append(branch)
        rows = [encode(p) for p in pieces]
        if not all(rows):
            continue
        # Reject a match if the *encoded* result changes ink far from the junction.
        old = np.vstack([paths[i], paths[j]])
        curves = profiles("\n".join([header, columns, *rows]) + "\n")
        new = np.vstack(curves)
        ok = True
        for a, b in ((old, new), (new, old)):
            dist, k = cKDTree(b[:, :2]).query(a[:, :2])
            away = np.linalg.norm(a[:, :2] - center, axis=1) > 5
            if (
                dist.max() > 1.85
                or np.max(dist[away], initial=0) > 0.94
                or np.mean(abs(a[:, 2] - b[k, 2])) > 0.38
            ):
                ok = False
        if not ok:
            continue
        # A T must remain joined and a crossing must still cross or touch.
        if len(curves) == 2:
            near = [
                c[np.linalg.norm(c[:, :2] - center, axis=1) < 3, :2] for c in curves
            ]
            if (
                min(map(len, near)) == 0
                or cKDTree(near[0]).query(near[1])[0].min() > 0.84
            ):
                continue
        actual = max(measured_angle(c, center) for c in curves[: len(pairs)])
        if actual > (28 if len(arms_) == 2 else 48):
            continue
        if ink is not None:
            diff = mismatch(curves, ink) - mismatch([paths[i], paths[j]], ink)
            if diff > (1.25 if len(arms_) == 2 else 2.5):
                continue
        used.update([i, j])
        lines[i] = rows[0]
        lines[j] = rows[1] if len(rows) > 1 else ""
        events.append(
            dict(
                kind={2: "join", 3: "T", 4: "X"}[len(arms_)],
                xy=center.round(2).tolist(),
                old=[i, j],
                before=round(float(before), 2),
                proposed=round(float(after), 2),
                after=round(float(actual), 2),
            )
        )
    mapping = np.cumsum([bool(row) for row in lines]) - 1
    for event in events:
        event["new"] = [int(mapping[i]) for i in event["old"] if lines[i]]
    result = "\n".join([header, columns, *filter(bool, lines)]) + "\n"
    return result, events
