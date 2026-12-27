"""Compare cumulative post-filters and pre-VMV texture suppression."""

from compress import alpha, b6, np, experiment, out
from clean_input import faces, root, region
from scipy.spatial import cKDTree
from concurrent.futures import ProcessPoolExecutor
import json


def sample(text):
    paths = []
    lengths = []
    for _, p in b6.decode(alpha.convert(text, True)):
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p[:, :2], axis=0), axis=1))]
        lengths.append(s[-1])
        q = np.linspace(0, s[-1], int(np.ceil(s[-1])) + 1)
        paths.append(np.column_stack([np.interp(q, s, a) for a in p.T]))
    return paths, np.array(lengths)


def variants(k, text, pre):
    paths, L = sample(text)
    lines = text.splitlines(keepends=True)
    rows = np.array(lines[2:])
    assert len(paths) == len(rows)
    xy = np.vstack(paths)[:, :2]
    ids = np.repeat(np.arange(len(paths)), list(map(len, paths)))
    W = np.array([p[:, 2].mean() for p in paths])
    protected = np.bincount(ids, region(k, *xy.T, 960)) > 0
    # Only compare against strokes with greater estimated ink mass.
    strength = (L + 1) * W

    def tangent(p):
        v = (
            p[min(2, len(p) - 1), :2] - p[0, :2]
            if len(p) < 2
            else np.gradient(p[:, :2], axis=0)
        )
        return np.atleast_2d(v) / np.maximum(
            np.linalg.norm(np.atleast_2d(v), axis=1, keepdims=True), 1e-6
        )

    unit = np.vstack([tangent(p) for p in paths])
    tree = cKDTree(xy)
    i, j = tree.query_pairs(4, output_type="ndarray").T
    other = ids[i] != ids[j]
    i, j = i[other], j[other]
    nearest = np.full(len(xy), 10.0)
    distance = np.linalg.norm(xy[i] - xy[j], axis=1)
    np.minimum.at(nearest, i, distance)
    np.minimum.at(nearest, j, distance)
    start = np.r_[0, np.flatnonzero(np.diff(ids)) + 1]
    end = np.r_[start[1:] - 1, len(ids) - 1]
    isolated = np.minimum.reduceat(nearest, start) > 1.8
    bridge = (nearest[start] < 1.45) & (nearest[end] < 1.45) & (L > 2)
    tiny = (L < 1.6) | ((L < 6) & isolated & (W < 1.1))
    near = np.zeros(len(xy), bool)
    parallel = (abs((unit[i] * unit[j]).sum(1)) > 0.82) & (distance < 3.5)
    for a, b in [(i, j), (j, i)]:
        near[a[parallel & (strength[ids[a]] < strength[ids[b]])]] = True
    overlap = np.add.reduceat(near.astype(float), start) / (end - start + 1)
    weak = (W < 0.62) & (L < 34) & (overlap > 0.55) & ~bridge
    v2 = tiny | weak
    masks = [tiny, v2]
    if pre:
        v4 = v2 | (
            ~bridge & ((L < 7) | ((W < 0.47) & (L < 28)) | ((W < 0.32) & (L < 55)))
        )
        # V5 retains longer connections but allows very small bridges to go.
        texture = (overlap > 0.35) & (L < 44) & (W < 0.86)
        faint = ((W < 0.65) & (L < 40)) | ((W < 0.45) & (L < 72))
        v5 = (
            v4
            | ((L < 5) & (W < 1.2))
            | ((L < 10) & (W < 0.62))
            | (~bridge & ((L < 13) | texture | faint))
        )
        masks = [v2, v4, v5]
    for mask in masks:
        yield "".join(lines[:2]) + "".join(rows[~mask | protected])


def run(k):
    d = root / k
    base = (out / k / "final.brush").read_text()
    texts = [
        base,
        *variants(k, base, False),
        *variants(k, (d / "final.brush").read_text(), True),
    ]
    paths, L = sample(base)
    ref = np.vstack(paths)
    long = np.repeat(L >= 30, list(map(len, paths)))
    face = region(k, *ref[:, :2].T, 960)
    results = []
    for n, text in enumerate(texts):
        (d / f"V{n}.brush").write_text(text)
        p, length = sample(text)
        points = np.vstack(p)
        dist = cKDTree(points[:, :2]).query(ref[:, :2])[0]
        local = region(k, *points[:, :2].T, 960)
        results.append(
            dict(
                strokes=len(p),
                faceWidth=round(float(points[local, 2].mean()), 3),
                bytes=len(text.encode()),
                tokens=len(experiment.enc.encode(text)),
                short=int(sum(length < 5)),
                coverage=[
                    round(float((dist[m] <= 1.5).mean()), 5)
                    for m in [long, face, np.ones(len(dist), bool)]
                ],
            )
        )
    print(k, [(a["strokes"], a["tokens"], a["coverage"]) for a in results], flush=True)
    return results


if __name__ == "__main__":
    assert len(faces) <= 50
    with ProcessPoolExecutor(4) as pool:
        data = dict(zip(faces, pool.map(run, faces)))
    (root / "stats.json").write_text(json.dumps(data, indent=2))
