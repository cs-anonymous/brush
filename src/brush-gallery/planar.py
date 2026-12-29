"""Line-constrained triangulation and oriented rings shared by the gallery and Studio."""

import ctypes as ct
from pathlib import Path

import cv2
import numpy as np
import shapely as sh
from scipy.spatial import cKDTree
import triangle

N = 960
grid = 1000
lib = Path(__file__).resolve().parents[2] / "build/fill-study/region.so"


def mesh(paths, img, box, *, runs=None):
    x0, y0, x1, y1 = box
    # Planarize the visible fragments; retain the whole V4 line for drawing.
    pieces = []
    meta = []
    for i, p in enumerate(paths):
        if len(p) < 2:
            continue
        d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
        if not d[-1]:
            continue
        d /= d[-1]
        take = np.diff(d) > 0
        if runs is not None:
            visible = np.zeros(len(take), bool)
            for first, last in runs[i]:
                visible[first:last] = True
            take &= visible
        if not take.any():
            continue
        pieces.append(np.stack([p[:-1], p[1:]], axis=1)[take])
        meta.append(np.column_stack([np.full(len(take), i), d[:-1], d[1:]])[take])
    pieces = np.concatenate(pieces) if pieces else np.empty((0, 2, 2))
    meta = np.concatenate(meta) if meta else np.empty((0, 3))
    frame = sh.box(*[v * grid for v in box])
    lines = sh.intersection(
        sh.union_all(sh.linestrings(pieces * grid), grid_size=1), frame, grid_size=1
    )
    parts = sh.get_parts(lines)
    parts = np.r_[parts[sh.get_dimensions(parts) == 1], sh.get_parts(frame.boundary)]
    xy, ix = sh.get_coordinates(parts, return_index=True)
    nodes, inv = np.unique(xy, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    nodes /= grid
    seg = np.stack([inv[:-1], inv[1:]], axis=1)[ix[:-1] == ix[1:]]
    ends = nodes[seg]
    # Associate a whole fragment, not only its midpoint, with a V4 span.
    # Marker zero is reserved for non-ink edges.
    bound = np.any(((ends == [x0, y0]).all(1) | (ends == [x1, y1]).all(1)), axis=1)
    seg = seg[~bound]
    ends = ends[~bound]
    tree = sh.STRtree(sh.linestrings(pieces))
    idx = tree.nearest(sh.points(ends.mean(1))) if len(ends) else np.empty(0,int)
    a, b = pieces[idx].transpose(1, 0, 2)
    diff = b - a
    t = np.clip(
        ((ends - a[:, None]) * diff[:, None]).sum(2) / (diff**2).sum(1)[:, None], 0, 1
    )
    err = np.linalg.norm(
        ends - (a[:, None] + t[:, :, None] * diff[:, None]), axis=2
    ).max(1)
    parent, lo, hi = meta[idx].T
    s = lo[:, None] + t * (hi - lo)[:, None]
    refs = np.column_stack([parent, s])
    # Sample colour edges at gradient maxima, including uninked transitions.
    blur = cv2.GaussianBlur(img, (3, 3), 0.65)
    y, x = np.nonzero(cv2.Canny(blur, 32, 68, L2gradient=True))
    gray = cv2.cvtColor(blur, cv2.COLOR_RGB2GRAY)
    gx, gy = [cv2.Sobel(gray, cv2.CV_32F, *k) for k in [(1, 0), (0, 1)]]
    mag = np.hypot(gx, gy)
    dx, dy = gx[y, x] / (mag[y, x] + 1e-5), gy[y, x] / (mag[y, x] + 1e-5)

    def sample(sign):
        from scipy.ndimage import map_coordinates

        return map_coordinates(mag, [y + sign * dy, x + sign * dx], order=1)

    left, right = sample(-1), sample(1)
    offset = np.clip(
        (right - left) / np.maximum(1.0, 2 * (2 * mag[y, x] - left - right)), -0.5, 0.5
    )
    hints = np.column_stack([x + 0.5 + dx * offset, y + 0.5 + dy * offset])
    hints = hints[cKDTree(nodes).query(hints)[0] > 1.15]
    coarse = np.mgrid[x0 + 4 : x1 : 8, y0 + 4 : y1 : 8].reshape(2, -1).T
    coarse = coarse[cKDTree(np.vstack([nodes, hints])).query(coarse)[0] > 2]
    points = np.unique(np.rint(np.vstack([hints, coarse]) * grid) / grid, axis=0)
    points = points[((points > [x0, y0]) & (points < [x1, y1])).all(1)]
    # Long straight constraints may pass through a regular support point.
    # Avoid unmarked Triangle-created subsegments in the provenance table.
    if np.max(np.linalg.norm(ends[:, 1] - ends[:, 0], axis=1), initial=0) > 2:
        collision = sh.STRtree(sh.linestrings(ends)).query(
            sh.points(points), predicate="dwithin", distance=0.001
        )[0]
        points = np.delete(points, np.unique(collision), axis=0)
    # The convex hull is exactly the four trimmed frame edges.
    pts = np.vstack([nodes, points])
    markers = np.arange(2, len(seg) + 2, dtype="i")
    markers[err > 0.002] = 1
    data = dict(vertices=np.rint(pts * grid))
    if len(seg):
        data.update(segments=seg, segment_markers=markers)
    m = triangle.triangulate(data, "pcQne" if len(seg) else "cQne")
    nodes = m["vertices"] / grid
    tri = m["triangles"]
    nbr = m["neighbors"]
    edges = np.stack([np.roll(tri, -1, axis=1), np.roll(tri, -2, axis=1)], axis=-1)

    def key(e):
        return e.min(-1).astype("i8") * len(nodes) + e.max(-1)

    k = key(m["edges"])
    order = k.argsort()
    match = order[np.searchsorted(k[order], key(edges))]
    ink = np.maximum(m["edge_markers"].ravel()[match] - 1, 0)
    assert np.count_nonzero(ink) == 2 * np.count_nonzero(markers > 1)
    stroke = np.full((N, N), 255, "u1")
    if runs is None:
        visible_paths = paths
    else:
        visible_paths = [
            p[a : b + 1] for p, spans in zip(paths, runs, strict=True) for a, b in spans
        ]
    if visible_paths:
        cv2.polylines(
            stroke, [np.rint(p).astype("i") for p in visible_paths], False, 0, 1
        )
    confidence = np.minimum(
        1, cv2.distanceTransform(stroke, cv2.DIST_L2, 3) / 3
    ) * np.exp(-mag / 100)
    return nodes, tri, nbr, ink, confidence, seg, refs


def solve(mesh_data, img, penalty):
    nodes, tri, nbr, ink, confidence, *_ = mesh_data
    owner = np.full((N, N), -1, "i")
    labels = np.empty(len(tri), "i")
    solve = ct.CDLL(str(lib)).partition
    solve.argtypes = [
        ct.c_int,
        ct.c_int,
        *[
            np.ctypeslib.ndpointer(dtype=d, flags="C_CONTIGUOUS")
            for d in ["d", "i", "i", "i", "u1", "f"]
        ],
        ct.c_double,
        ct.c_void_p,
        ct.c_void_p,
    ]
    initial = solve(
        N,
        len(tri),
        nodes,
        tri,
        nbr,
        ink,
        img,
        confidence,
        penalty,
        owner.ctypes.data,
        labels.ctypes.data,
    )
    return labels, owner, initial


def simplify(chains, source, tolerance=0.64):
    # Simplify only once per undirected seam. Revert crossing replacements.
    original = sh.linestrings(
        np.concatenate(chains),
        indices=np.repeat(np.arange(len(chains)), list(map(len, chains))),
    )
    approx = sh.simplify(original, tolerance, preserve_topology=False)
    eligible = (
        (source < 0)
        & (sh.get_num_points(approx) < sh.get_num_points(original))
        & sh.is_simple(approx)
    )
    eligible &= ~sh.is_closed(original) | (sh.get_num_points(approx) >= 4)
    result = np.where(eligible, approx, original)
    while eligible.any():
        active = np.flatnonzero(eligible)
        a, b = sh.STRtree(result).query(result[active], predicate="intersects")
        a = active[a]
        use = a != b
        a, b = a[use], b[use]
        bad = np.unique(a[~sh.touches(result[a], result[b])])
        if not len(bad):
            break
        result[bad] = original[bad]
        eligible[bad] = False
    return result


def contours(m, labels, count, *, tolerance=0.64, resolution=1_000_000):
    nodes, tri, nbr, ink, _, seg, refs = m
    other = np.where(nbr < 0, -1, labels[nbr])
    # Directed boundary half-edges, CCW in mathematical coordinates.
    i, j = np.nonzero(labels[:, None] != other)
    start = tri[i, (j + 1) % 3]
    end = tri[i, (j + 2) % 3]
    marker = ink[i, j] - 1
    # The background may have no visible ink (e.g. a single sky gradient).
    if not len(refs):
        seg, refs = np.zeros((1, 2), int), np.zeros((1, 3))
    src = refs[marker, 0].astype(int)
    src[marker < 0] = -1
    forward = seg[marker, 0] == start
    t0, t1 = np.where(forward[:, None], refs[marker, 1:], refs[marker, 1:][:, ::-1]).T
    eps = (
        0.002
        / np.maximum(1e-8, np.linalg.norm(nodes[start] - nodes[end], axis=1))
        * abs(t1 - t0)
    )
    twin = {(a, b): k for k, (a, b) in enumerate(zip(start.tolist(), end.tolist()))}
    reverse = np.array([twin.get((b, a), -1) for a, b in twin])
    ids = np.full_like(nbr, -1)
    ids[i, j] = np.arange(len(i))
    # Walk around each vertex through adjacent triangles of this same region.
    side = (j + 1) % 3
    nxt = ids[i, side]
    row = i.copy()
    while (nxt < 0).any():
        q = np.flatnonzero(nxt < 0)
        old = row[q]
        row[q] = nbr[old, side[q]]
        side[q] = ((nbr[row[q]] == old[:, None]).argmax(1) + 1) % 3
        nxt[q] = ids[row[q], side[q]]
    assert (start[nxt] == end).all()
    degree = np.bincount(np.r_[start, end[reverse < 0]], minlength=len(nodes))
    cut = (
        (degree[end] != 2)
        | (src != src[nxt])
        | (
            (src >= 0)
            & (
                (abs(t1 - t0[nxt]) > eps + eps[nxt] + 1e-9)
                | ((t1 - t0) * (t1[nxt] - t0[nxt]) <= 0)
            )
        )
    )
    corners = ((nodes == nodes.min(0)) | (nodes == nodes.max(0))).all(1)
    cut |= corners[end]
    used = np.zeros(len(start), bool)
    chains = []
    spans = []
    ref = np.zeros(len(start), int)
    junctions = {}
    edges = []
    starts = np.r_[nxt[cut], np.arange(len(start))].tolist()
    for a in starts:
        if used[a]:
            continue
        group = [a]
        b = a
        while not cut[b] and nxt[b] != a:
            b = nxt[b]
            group.append(b)
        rev = reverse[group]
        used[group] = True
        num = len(edges) + 1
        ref[group] = num
        if rev[0] >= 0:
            assert (rev >= 0).all() and not used[rev].any()
            used[rev] = True
            ref[rev] = -num
        ids0 = [junctions.setdefault(k, len(junctions)) for k in (start[a], end[b])]
        edges.append(ids0)
        if src[a] >= 0:
            ids0.extend(
                [int(src[a]), round(t0[a] * resolution), round(t1[b] * resolution)]
            )
        chains.append(nodes[[*start[group], end[b]]])
        spans.append(src[a])
    spans = np.array(spans)
    simplified = simplify(chains, spans, tolerance)
    for edge, path in zip(edges, simplified):
        if len(edge) == 2 and len(path.coords) > 2:
            edge.append(
                np.rint(np.array(path.coords)[1:-1] * grid).astype(int).ravel().tolist()
            )
    rings = [[] for _ in range(count)]
    used[:] = False
    for a in starts:
        if used[a]:
            continue
        ring = []
        b = a
        while not used[b]:
            used[b] = True
            if not ring or ref[b] != ring[-1]:
                ring.append(int(ref[b]))
            b = nxt[b]
        assert b == a
        if len(ring) > 1 and ring[0] == ring[-1]:
            ring.pop()
        rings[labels[i[a]]].append(ring)
    length = np.linalg.norm(nodes[start] - nodes[end], axis=1)
    counts = np.zeros(len(edges) + 1, int)
    signs = np.zeros_like(counts)
    for face in rings:
        assert face
        for ring in face:
            for a, b in zip(ring, ring[1:] + ring[:1]):
                assert edges[abs(a) - 1][int(a > 0)] == edges[abs(b) - 1][int(b < 0)]
                counts[abs(a)] += 1
                signs[abs(a)] += 1 if a > 0 else -1
    assert np.all((counts[1:] > 0) & (counts[1:] <= 2))
    assert not signs[counts == 2].any()
    stats = dict(
        edges=len(edges),
        shared=int((counts == 2).sum()),
        frame=int((counts == 1).sum()),
        inkEdges=int((spans >= 0).sum()),
        paths=int(len(set(spans[spans >= 0]))),
        boundary=float(length[reverse >= 0].sum() / 2),
        reused=float(length[src >= 0].sum() / 2),
        touch=int(len(np.unique(labels[i[reverse < 0]]))),
        points=int(
            len(junctions) + sum((len(e[2]) // 2 if len(e) == 3 else 0) for e in edges)
        ),
        rings=sum(map(len, rings)),
    )
    return (
        np.rint(nodes[list(junctions)] * grid).astype(int).tolist(),
        edges,
        rings,
        stats,
    )


def partition(m, img, box, penalty, refine=None):
    labels, owner, initial = solve(m, img, penalty)
    if refine is not None:
        labels = refine(m, labels)
    x, y, u, v = box
    pix = owner[y:v, x:u]
    assert (pix >= 0).all()
    area = np.bincount(labels[pix.ravel()], minlength=len(labels))
    # A narrow sliver may contain no pixel centres. Absorb it across
    # its longest contact with a measurable region, without bridging a gap.
    nodes, tri, nbr = m[:3]
    while (area[labels] == 0).any():
        i, j = np.nonzero(
            (area[labels, None] == 0) & (nbr >= 0) & (area[labels[nbr]] > 0)
        )
        assert len(i)
        length = np.linalg.norm(
            nodes[tri[i, (j + 1) % 3]] - nodes[tri[i, (j + 2) % 3]], axis=1
        )
        k = length.argmax()
        labels[labels == labels[i[k]]] = labels[nbr[i[k], j[k]]]
    order = np.argsort(-area)
    count = len(np.unique(labels))
    assert area[order[count - 1]] > 0
    index = np.empty(len(labels), "i")
    index[order] = np.arange(len(labels))
    labels = index[labels]
    indices = np.argsort(labels[pix.ravel()], kind="stable")
    groups = np.split(indices, area[order].cumsum()[: count - 1])
    return labels, groups, initial


def union_rings(parts, labels, count):
    """Splice out internal twins. Preserve the cyclic order even at point contacts."""
    successor = {}
    owner = {}
    for rings, label in zip(parts, labels):
        if label < 0:
            continue
        for ring in rings:
            for e, f in zip(ring, ring[1:] + ring[:1]):
                successor[e] = f
                owner[e] = label
    active = {e for e in owner if owner[e] != owner.get(-e)}
    result = [[] for _ in range(count)]
    for first in successor:
        if first not in active:
            continue
        ring = []
        e = first
        while True:
            active.remove(e)
            ring.append(e)
            e = successor[e]
            while owner[e] == owner.get(-e):
                e = successor[-e]
            if e == first:
                break
        result[owner[first]].append(ring)
    assert not active and all(result)
    return result
