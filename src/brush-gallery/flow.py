"""Second-pass B6A cleanup. Work on complete strokes, before meshing."""

from pathlib import Path
import json
import numpy as np
import cv2
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter1d, map_coordinates
from junctions import profiles, unit, encode, resample, b6
from fair_ink import anchors

root = Path(__file__).resolve().parents[2] / "build"
dest = root / "brush-flow"


def bends(p):
    # Opposite signed turns on either side of a short span indicate a wobble.
    v = p[4:, :2] - p[:-4, :2]
    angle = np.unwrap(np.arctan2(v[:, 1], v[:, 0]))
    turn = angle[4:] - angle[:-4]
    mask = np.zeros(len(p))
    for step in (3, 5, 8):
        if len(turn) <= step:
            continue
        a, b = turn[:-step], turn[step:]
        hits = np.flatnonzero((a * b < 0) & (np.minimum(abs(a), abs(b)) > 0.105))
        mask[hits + 4 + step // 2] = 1
    return mask


def smooth(p):
    # Odd extension fixes endpoints. Back off on corners and circular arcs.
    if len(p) < 11:
        return p
    mask = bends(p)
    if not mask.any():
        return p
    xy = p[:, :2]

    def blur(s):
        a = np.pad(xy, ((40, 40), (0, 0)), mode="reflect", reflect_type="odd")
        return gaussian_filter1d(a, s, axis=0)[40:-40]

    broad = blur(min(9, len(p) / 6))
    fine = blur(2)
    speed = np.linalg.norm(np.gradient(broad, axis=0), axis=1)
    w = np.clip((speed - 0.77) / 0.18, 0, 1)[:, None]
    delta = fine + w * (broad - fine) - xy
    shift = delta / np.maximum(1, np.linalg.norm(delta, axis=1, keepdims=True) / 1.85)
    return np.column_stack(
        (xy + shift * np.minimum(1, gaussian_filter1d(mask, 7) * 24)[:, None], p[:, 2])
    )


def bridges(paths, ink):
    ends = [(i, q) for i, p in enumerate(paths) if len(p) >= 14 for q in (p, p[::-1])]
    if not ends:
        return []
    xy = np.array([q[0, :2] for i, q in ends])
    cand = []
    for a, b in sorted(cKDTree(xy).query_pairs(24)):
        i, p = ends[a]
        j, q = ends[b]
        if i == j:
            continue
        diff = xy[b] - xy[a]
        gap = np.linalg.norm(diff)
        u = unit(p[0, :2] - p[9, :2])
        v = unit(q[9, :2] - q[0, :2])
        if u @ v < 0.91:
            continue
        if gap > 2 and min(u @ unit(diff), v @ unit(diff)) < 0.9:
            continue
        wa, wb = [np.median(s[:9, 2]) for s in (p, q)]
        if max(wa, wb) > 2 * min(wa, wb) + 0.35:
            continue
        if gap > 4 and max(wa, wb) > 1.2:
            continue
        t = np.linspace(0, 1, max(3, int(2 * gap) + 1))[:, None]
        line = xy[a] + t * diff
        if gap > 2:
            z = map_coordinates(ink, line.T[::-1] - 0.5, order=1)
            if (z > 0.047).mean() < 0.78 or np.median(z) < 0.095:
                continue
        if len(p) + len(q) > 220 and gap > 2:
            continue
        cand.append((gap + 30 * (1 - u @ v) + abs(wa - wb), a, b))
    # Chain continuations, never close a loop or use an endpoint twice.
    used = {}
    parent = list(range(len(paths)))

    def find(i):
        while parent[i] != i:
            i = parent[i]
        return i

    for _, a, b in sorted(cand):
        i, j = find(ends[a][0]), find(ends[b][0])
        if i == j or a in used or b in used:
            continue
        parent[i] = j
        used[a] = b
        used[b] = a
    result = []
    for a in range(len(ends)):
        if a in used or a ^ 1 not in used:
            continue
        chain = []
        while True:
            chain.append(ends[a])
            if a ^ 1 not in used:
                break
            a = used.pop(a ^ 1)
            del used[a]
        result.append(chain)
    return result


def clean(code, ink):
    head, cols, *rows = code.splitlines()
    paths = profiles(code)
    keep = dict(enumerate(rows))
    # Discard short spurs only if longer strokes already cover them.
    long = [p for p in paths if len(p) >= 12]
    if long:
        xy = np.vstack(long)
        d = cKDTree(xy[:, :2])
        for i, p in enumerate(paths):
            if len(p) >= 12:
                continue
            dist, j = d.query(p[:, :2])
            if np.mean(dist < xy[j, 2] / 2 + 0.8) >= 0.8:
                del keep[i]
    for i, p in enumerate(paths):
        if len(p) < 14:
            continue
        candidate = smooth(p)
        if candidate is p:
            continue
        q = anchors(candidate[:, :2], 0.34)
        w, o, g = rows[i].split("\t")
        if 2 <= len(q) <= len(b6.anchors(o, g, 26)) + 1:
            keep[i] = w + "\t" + b6.geometry(q, 26)
    for chain in bridges(paths, ink):
        p = resample(np.vstack([p for i, p in chain]))
        row = encode(smooth(p))
        if row:
            for i, _ in chain:
                del keep[i]
            keep[chain[0][0]] = row
    return "\n".join([head, cols, *keep.values()]) + "\n"


def run(key):
    d = root / "brush-refined" / str(key)
    out = dest / str(key)
    out.mkdir(parents=True, exist_ok=True)
    ink = (
        1
        - cv2.resize(
            cv2.imread(str(d / "line.png"), 0), (960, 960), interpolation=cv2.INTER_AREA
        )
        / 255
    )
    code = (d / "fair.brush").read_text()
    auto = clean(code, ink)
    (out / "auto.brush").write_text(auto)

    recipe = json.loads(Path(__file__).with_name("eye.json").read_text())
    if int(key) == recipe["id"]:
        (out / "guided.brush").write_text(guide(code, ink, recipe))


def guide(code, ink, recipe):
    """Replace selected rows with hand-directed splines. Never guess row IDs."""
    import hashlib
    from compress import alpha, experiment

    if hashlib.sha256(code.encode()).hexdigest() != recipe["sha256"]:
        raise ValueError("Guide belongs to a different B6A revision")
    head, cols, *rows = code.splitlines()
    omit = set(recipe["remove"])
    rest = (
        "\n".join([head, cols, *[s for i, s in enumerate(rows) if i not in omit]])
        + "\n"
    )
    out = clean(rest, ink)
    for strokes in recipe["groups"].values():
        for w, *points in strokes:
            t = np.rint(np.linspace(0, 100, len(w))).astype(int)
            q = b6.split(np.rint(np.array(points) * 4).astype(int), 26)
            out += (
                alpha.encode(experiment.widths(t, w, 32))
                + "\t"
                + b6.geometry(q, 26)
                + "\n"
            )
    return out


if __name__ == "__main__":
    import sys
    from concurrent.futures import ProcessPoolExecutor

    keys = sys.argv[1:] or [
        r["id"] for r in json.loads((root / "brush-refined/manifest.json").read_text())
    ]
    with ProcessPoolExecutor(8) as pool:
        list(pool.map(run, keys))
