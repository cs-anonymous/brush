"""Fit virtual edges once per seam and audit shared geometry in drawing units."""

from concurrent.futures import ProcessPoolExecutor
import csv
import json
import shutil
import zipfile
import argparse
import cv2
import numpy as np
import shapely as sh
from fair_ink import sample, crossings
from fair_layers import old, dest, here
from compress import b3, b6


def points(code):
    return [b6.anchors(*r.split("\t")[1:], 26) for r in code.splitlines()[2:]]


def ink_stats(before, after):
    rows = [points(p["stroke"]["b6a"]) for p in (before, after)]
    sm = [[sample(p) for p in ps] for ps in rows]
    masks = crossings(sm[0])
    angles = [[], []]
    displacement = []
    for p, q, mask in zip(*sm, masks):
        if len(p) < 7:
            continue
        u = np.linspace(0, 1, len(p))
        r = np.stack([np.interp(u, np.linspace(0, 1, len(q)), z) for z in q.T], axis=1)
        displacement.extend(np.linalg.norm(r - p, axis=1))
        for target, x in zip(angles, (p, r)):
            v = x[2:] - x[:-2]
            v /= np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-6)
            a = np.arccos(np.clip((v[:-2] * v[2:]).sum(1), -1, 1))
            target.extend(np.degrees(a[mask[2:-2]]))
    return dict(
        oldKnots=sum(map(len, rows[0])),
        knots=sum(map(len, rows[1])),
        oldTurn=np.mean(angles[0]),
        turn=np.mean(angles[1]),
        drift95=np.percentile(displacement, 95),
    )


def paths(obj):
    nodes = np.asarray(obj["nodes"]) / obj["grid"]
    curves = [b3.curve(p) for p in points(obj["stroke"]["b6a"])]
    s = [b3.arclength(p) for p in curves]
    for edge in obj["edges"]:
        a, b, *tail = edge
        mid = []
        if len(tail) == 3:
            k, start, end = tail
            d = s[k] * 1e6 / max(s[k][-1], 1e-9)
            mid = curves[k][(d > min(start, end)) & (d < max(start, end))]
            if start > end:
                mid = mid[::-1]
        elif tail:
            mid = np.array(tail[0]).reshape(-1, 2) / obj["grid"]
        yield np.array([nodes[a], *mid, nodes[b]])


def cubic(p, grid, relax=1.0):
    closed = np.array_equal(p[0], p[-1])
    # RDP is only a knot proposal. Keep shared endpoints fixed even on loops.
    q = (
        cv2.approxPolyDP(p.astype("f"), 1.35 * relax, False)
        .reshape(-1, 2)
        .astype(float)
    )
    if closed:
        if len(q) < 3 or not np.allclose(q[0], p[0]):
            q = p[:-1]
        if not np.allclose(q[-1], p[0]):
            q = np.vstack([q, p[0]])
    q[0] = p[0]
    q[-1] = p[-1]
    if len(q) == 2:
        return [], q
    if len(q) < 3:
        return None, p
    # Round the interior with tangent-continuous joins and short handles.
    change = (q[:-2] + q[2:] - 2 * q[1:-1]) * 0.16 * relax
    q[1:-1] += change / np.maximum(
        1, np.linalg.norm(change, axis=1, keepdims=True) / 0.95
    )
    d = np.diff(q, axis=0)
    length = np.linalg.norm(d, axis=1, keepdims=True)
    unit = d / np.maximum(1e-8, length)
    tangent = np.vstack([unit[0], unit[1:] + unit[:-1], unit[-1]])
    if closed:
        tangent[0] = tangent[-1] = unit[0] + unit[-1]
    tangent /= np.maximum(1, np.linalg.norm(tangent, axis=1, keepdims=True))
    controls = np.stack(
        [
            q[:-1],
            q[:-1] + tangent[:-1] * length * 0.31,
            q[1:] - tangent[1:] * length * 0.31,
            q[1:],
        ],
        axis=1,
    )
    controls = np.rint(controls * grid).astype(int)
    t = np.arange(16) / 16
    basis = np.stack(
        [(1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t**3], axis=1
    )
    trial = np.vstack([(basis @ controls).reshape(-1, 2) / grid, p[-1]])
    return ["C", controls[:, 1:].reshape(-1).tolist()[:-2]], trial


def smooth(obj, lines):
    grid = obj["grid"]
    original = lines.copy()
    # Retry rejected chains with smaller shifts. A narrow passage can
    # invalidate a coarse proposal without invalidating all curvature.
    for scale in (1.0, 0.42):
        smooth_pass(obj, lines, original, grid, scale)


def smooth_pass(obj, lines, original, grid, scale):
    changes = {}
    test = lines.copy()
    for i, e in enumerate(obj["edges"]):
        if len(e) != 3:
            continue
        new, q = cubic(original[i], grid, scale)
        if new is not None:
            changes[i] = new
            test[i] = q

    # Intersections are checked against ink and other proposals. On conflict
    # restore the original and check again, including the restored neighbours.
    def shapes(items):
        return sh.linestrings(
            np.concatenate(items),
            indices=np.repeat(np.arange(len(items)), list(map(len, items))),
        )

    previous = shapes(lines)
    trial = shapes(test)
    active = np.zeros(len(lines), bool)
    active[list(changes)] = True
    good = sh.is_simple(trial) & (sh.hausdorff_distance(previous, trial) <= 2.1)
    active &= good
    trial[~active] = previous[~active]
    while active.any():
        ids = np.flatnonzero(active)
        a, b = sh.STRtree(trial).query(trial[ids], predicate="intersects")
        a = ids[a]
        mask = a != b
        a, b = a[mask], b[mask]
        bad = np.unique(a[~sh.touches(trial[a], trial[b])])
        if not len(bad):
            break
        trial[bad] = previous[bad]
        active[bad] = False
    for i in np.flatnonzero(active):
        obj["edges"][i][2:] = changes[i]
        lines[i] = test[i]


def audit(obj, lines):
    edges = obj["edges"]
    length = np.array([b3.arclength(p)[-1] for p in lines])
    ink = np.array([len(e) == 5 for e in edges])
    frame = np.zeros(len(edges), bool)
    for i, p in enumerate(lines):
        if ink[i]:
            continue
        frame[i] = any(np.all(p[:, j % 2] == c) for j, c in enumerate(obj["box"]))

    def used(keys):
        ids = np.zeros(len(edges), bool)
        for k in keys:
            for f in obj[k]:
                for ring in f[1]:
                    ids[np.abs(ring) - 1] = True
        return ids & ~frame

    base = used(["fill"])
    lit = used(["shadow", "highlight"])

    def spans(keys):
        return sum(len(p[1]) for k in keys for p in obj[k])

    return dict(
        flatRings=spans(["fill"]),
        lightRings=spans(["shadow", "highlight"]),
        handles=sum((len(e[3]) + 2) // 3 for e in edges if len(e) == 4),
        virtualPoints=sum(
            (
                len(e[2]) // 2
                if len(e) == 3
                else (len(e[3]) - 4) // 6 if len(e) == 4 else 0
            )
            for e in edges
        ),
        flatLength=length[base].sum(),
        flatInk=length[base & ink].sum(),
        lightLength=length[lit].sum(),
        lightShared=length[lit & (base | ink)].sum(),
        lightVirtual=length[lit & base & ~ink].sum(),
        cubics=sum(len(e) == 4 for e in edges),
    )


def finish(key):
    d = dest / key
    for name in ("reference.png", "thumb.jpg", "60000.js"):
        shutil.copyfile(old / key / name, d / name)
    before = json.loads((d / "60000.js").read_text().split(",", 1)[1][:-1])
    obj = json.loads((d / "mesh.json").read_text())
    stats = ink_stats(before, obj)
    stats.update(
        {
            "old" + k[0].upper() + k[1:]: v
            for k, v in audit(before, list(paths(before))).items()
        }
    )
    lines = list(paths(obj))
    smooth(obj, lines)
    stats.update(audit(obj, lines))
    raw = json.dumps(obj, separators=(",", ":"), allow_nan=False)
    (d / "fair.js").write_text(f"loadProject({key},{raw})")
    (d / f"{key}.brush.json").write_text(raw)
    print(key, stats["cubics"], len(raw), flush=True)
    return dict(id=key, **stats)


def package(data):
    with zipfile.ZipFile(dest.with_suffix(".zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for f in ["index.html", "manifest.json", "geometry.csv", "results.csv"]:
            z.write(dest / f, f)
        for row in data:
            k = str(row["id"])
            for f in ["thumb.jpg", "reference.png", "60000.js", "fair.js"]:
                z.write(dest / k / f, k + "/" + f)
    with zipfile.ZipFile(
        dest.parent / "brush-fair-projects.zip", "w", zipfile.ZIP_DEFLATED
    ) as z:
        for row in data:
            k = str(row["id"])
            z.write(dest / k / (k + ".brush.json"), k + ".brush.json")
            z.write(dest / k / "fair.brush", k + ".brush")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--page", action="store_true")
    parser.add_argument("--zip", action="store_true")
    args = parser.parse_args()
    data = json.loads((old / "manifest.json").read_text())
    for r in data:
        r.update(fair=True, fine=False)
    if not (args.page or args.zip):
        with ProcessPoolExecutor(10) as pool:
            results = list(pool.map(finish, [str(r["id"]) for r in data]))
        with (dest / "geometry.csv").open("w", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=results[0])
            writer.writeheader()
            writer.writerows(results)
    (dest / "manifest.json").write_text(json.dumps(data, ensure_ascii=False, indent=2))
    engine = (here / "renderer.js").read_text().split("// Only the viewport")[0]
    text = (here / "light.html").read_text().replace("/*ENGINE*/", engine)
    (dest / "index.html").write_text(
        text.replace(
            "PANEL_ROWS", json.dumps(data, ensure_ascii=False).replace("<", r"\u003c")
        )
    )
    if args.zip:
        package(data)
