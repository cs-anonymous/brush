"""Probe endpoint-constrained gap edges. Not a full Delaunay Painting solver."""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json
import shapely as sh
import triangle
from compress import out, b6, alpha, np

dest = out.parent / "brush-topology"
limits = (0, 3, 8)
grid = 1000


def build(paths):
    # Integer grid protects near-coincident intersections in the PSLG.
    coords = []
    meta = []
    ends = []
    for i, p in enumerate(paths):
        if len(p) < 2:
            continue
        dist = np.r_[0, np.linalg.norm(np.diff(p, axis=0), axis=1).cumsum()]
        if dist[-1] == 0:
            continue
        dist /= dist[-1]
        edges = np.stack([p[:-1], p[1:]], axis=1)
        valid = dist[1:] > dist[:-1]
        coords.append(edges[valid])
        meta.append(
            np.column_stack((np.full(len(edges), i), dist[:-1], dist[1:]))[valid]
        )
        ends.extend(p[[0, -1]])
    coords = np.concatenate(coords)
    meta = np.concatenate(meta)
    lines = sh.linestrings(coords)
    noded = sh.get_parts(sh.union_all(sh.linestrings(coords * grid), grid_size=1))
    pts, idx = sh.get_coordinates(noded, return_index=True)
    verts, ix = np.unique(pts, axis=0, return_inverse=True)
    seg = np.column_stack([ix.ravel()[:-1], ix.ravel()[1:]])[idx[:-1] == idx[1:]]
    mesh = triangle.triangulate(dict(vertices=verts, segments=seg), "pcQe")
    nodes = mesh["vertices"] / grid
    assert len(nodes) == len(verts) and np.array_equal(verts, mesh["vertices"])
    endpoints = set(map(tuple, np.rint(np.array(ends) * grid)))
    tip = np.array([tuple(v) in endpoints for v in verts])
    # Use original constraints, not Triangle's additional convex hull as a frame.
    all_edges = mesh["edges"]

    def key(e):
        return e.min(1).astype("i8") * len(verts) + e.max(1)

    cand = all_edges[tip[all_edges].any(1) & ~np.isin(key(all_edges), key(seg))]
    length = np.linalg.norm(nodes[cand[:, 0]] - nodes[cand[:, 1]], axis=1)
    keep = length <= max(limits)
    cand, length = cand[keep], length[keep]
    # Project noded fragments onto original V4 sample intervals. Diagnostic only.
    source = sh.STRtree(lines).nearest(sh.points(nodes[seg].mean(1)))
    a, b = coords[source].transpose(1, 0, 2)
    diff = b - a
    t = np.clip(
        ((nodes[seg] - a[:, None]) * diff[:, None]).sum(2) / (diff**2).sum(1)[:, None],
        0,
        1,
    )
    err = np.linalg.norm(
        nodes[seg] - (a[:, None] + t[:, :, None] * diff[:, None]), axis=2
    ).max(1)
    parent, lo, hi = meta[source].T
    s = lo[:, None] + t * (hi - lo)[:, None]
    parent[err > 0.002] = -1
    return nodes, seg, cand, length, np.column_stack([parent, s]), tip


def select(nodes, seg, cand, length, tip):
    # Only continue a dangling end in its forward half plane.
    degree = np.bincount(seg.ravel(), minlength=len(nodes))
    free = tip & (degree == 1)
    prev = np.zeros(len(nodes), int)
    for a, b in (seg.T, seg.T[::-1]):
        prev[a] = b
    direction = nodes - nodes[prev]
    direction /= np.maximum(np.linalg.norm(direction, axis=1, keepdims=True), 1e-9)
    diff = (nodes[cand[:, 1]] - nodes[cand[:, 0]]) / length[:, None]
    dot = np.column_stack(
        [(direction[cand[:, 0]] * diff).sum(1), -(direction[cand[:, 1]] * diff).sum(1)]
    )
    score = np.where(free[cand], dot, -2).max(1)
    chosen = np.zeros(len(cand), bool)
    used = set()
    for j in np.argsort(length + 1.5 * (1 - score)):
        if score[j] < 0 or length[j] > 3:
            continue
        tips = {q for q in cand[j] if free[q]}
        if not tips & used:
            chosen[j] = True
            used.update(tips)
    return chosen


def measure(nodes, seg, cand, mask, limit, clip):
    edges = np.vstack([seg, cand])
    indices = np.r_[np.arange(len(seg)), len(seg) + np.flatnonzero(mask)]
    lookup = {tuple(pt): i for i, pt in enumerate(nodes)}
    ids = {(a, b): i for i, (a, b) in enumerate(edges, 1)}
    polys = sh.get_parts(sh.polygonize(sh.linestrings(nodes[edges[indices]])))
    areas = sh.area(sh.intersection(polys, clip))
    rings = []
    usage = np.zeros(len(edges) + 1, "i")
    for poly, area in zip(polys, areas):
        if area <= 0:
            continue
        face = []
        for loop in [poly.exterior, *poly.interiors]:
            v = [lookup[q] for q in loop.coords]
            ring = [ids.get((a, b)) or -ids[b, a] for a, b in zip(v, v[1:])]
            np.add.at(usage, np.abs(ring), 1)
            face.append(ring)
        rings.append(face)
    assert usage.max() <= 2
    shared = usage[1 : len(seg) + 1] == 2
    lengths = np.linalg.norm(nodes[seg[:, 0]] - nodes[seg[:, 1]], axis=1)
    stats = dict(
        limit=limit,
        faces=len(rings),
        large=int((areas >= 64).sum()),
        coverage=float(areas.sum() / clip.area),
        largest=float(areas.max(initial=0) / clip.area),
        bridges=int((usage[len(seg) + 1 :] > 0).sum()),
        sharedLength=float(lengths[shared].sum()),
    )
    return stats, rings


def run(row):
    k = str(row["id"])
    raw = (out / k / "V4.brush").read_text()
    paths = [p[:, :2] for _, p in b6.decode(alpha.convert(raw, True))]
    nodes, seg, cand, length, refs, tip = build(paths)
    w, h = row["content"]
    clip = sh.box(480 - w / 2, 480 - h / 2, 480 + w / 2, 480 + h / 2)
    # Prefix ordering keeps signed edge IDs stable across gap thresholds.
    order = np.argsort(length)
    cand, length = cand[order], length[order]
    stages = []
    faces = []
    for limit in (*limits, "select"):
        mask = (
            select(nodes, seg, cand, length, tip)
            if limit == "select"
            else length <= limit
        )
        stats, rings = measure(nodes, seg, cand, mask, limit, clip)
        stages.append(stats)
        faces.append(rings)
    obj = dict(
        nodes=nodes.tolist(),
        edges=np.vstack([seg, cand]).tolist(),
        paths=refs.round(8).tolist(),
        faces=faces,
    )
    (dest / (k + ".js")).write_text(
        "show(" + k + "," + json.dumps(obj, separators=(",", ":")) + ")"
    )
    print(k, flush=True)
    return dict(
        id=row["id"],
        game=row["game"],
        unmapped=int((refs[:, 0] < 0).sum()),
        segments=len(seg),
        stages=stages,
    )


if __name__ == "__main__":
    dest.mkdir(exist_ok=True)
    rows = json.loads((out.parent / "brush-gradient/manifest.json").read_text())
    with ProcessPoolExecutor(6) as pool:
        result = list(pool.map(run, rows))
    (dest / "report.json").write_text(json.dumps(result, indent=2, ensure_ascii=False))

    (dest / "index.html").write_text(
        Path(__file__)
        .with_suffix(".html")
        .read_text()
        .replace(
            "/*DATA*/", json.dumps(result, ensure_ascii=False).replace("<", r"\u003c")
        )
    )
