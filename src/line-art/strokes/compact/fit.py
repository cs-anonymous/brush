"""Create B3 variants from matched B2 paths without changing stroke identities."""

import sys
from pathlib import Path
import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.interpolate import CubicSpline

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root.parents[2] / "brush"))
import b3  # noqa: E402
import tsv  # noqa: E402
from brush import save  # noqa: E402


def simplify(p, d, tol):
    # RDP proposes anchors. Reinsert points where the actual spline bows out.
    samples = p.astype("f")
    idx = set(map(tuple, cv2.approxPolyDP(samples, tol, False).reshape(-1, 2)))
    ids = np.array([i for i, x in enumerate(samples) if tuple(x) in idx])
    ids = np.unique(np.r_[0, ids, len(p) - 1])
    for _ in range(7):
        q = np.rint(p[ids] * 4).astype(int)
        keep = np.r_[True, np.diff(q, axis=0).any(axis=1)]
        q, ids = q[keep], ids[keep]
        if len(ids) < 2:
            break
        s = b3.arclength(q / 4)
        pred = CubicSpline(s, q / 4, bc_type="natural")(np.interp(d, d[ids], s))
        err = np.linalg.norm(pred - p, axis=1)
        add = []
        for a, b in zip(ids, ids[1:]):
            if b <= a + 1:
                continue
            i = a + np.argmax(err[a:b])
            if err[i] > tol * 1.35:
                add.append(i)
        if not add:
            break
        ids = np.unique(np.r_[ids, add])
    return q


def fit_width(u, w, tol):
    if np.max(np.abs(w - np.median(w))) < tol:
        return str(max(1, round(np.median(w) * 8)))
    # Fit width against normalized travel, independently of centerline knots.
    pts = cv2.approxPolyDP(np.c_[u * 10000, w].astype("f"), tol, False).reshape(-1, 2)
    nodes = {round(float(t) / 100): max(1, round(float(v) * 8)) for t, v in pts}
    nodes[0] = max(1, round(float(w[0]) * 8))
    nodes[100] = max(1, round(float(w[-1]) * 8))
    if len(set(nodes.values())) == 1:
        return str(nodes[0])
    return " ".join(
        str(nodes[i]) if i in (0, 100) else f"{i}:{nodes[i]}" for i in sorted(nodes)
    )


def fit(row, sigma, tol, wtol):
    p = tsv.anchors(row, 8)
    w = np.fromstring(row["W"], sep=" ") / 16
    d = b3.arclength(p)
    if len(p) == 1:
        return (
            str(max(1, round(w[0] * 8)))
            + "\t"
            + b3.geometry(np.rint(p * 4).astype(int))
        )
    u = np.linspace(0, d[-1], max(3, round(d[-1] * 2) + 1))
    v = np.column_stack([np.interp(u, d, c) for c in (*p.T, w)])
    g = gaussian_filter1d(v, sigma / (u[1] - u[0]), axis=0, mode="nearest")
    # Preserve the endpoints and limit the displacement at sharp turns.
    shift = g[:, :2] - v[:, :2]
    shift *= np.minimum(
        1, tol * 1.35 / np.maximum(1e-9, np.linalg.norm(shift, axis=1))
    )[:, None]
    shift[[0, -1]] = 0
    smooth = v[:, :2] + shift
    q = simplify(smooth, u, tol)
    dist = b3.arclength(smooth)
    profile = (
        fit_width(dist / dist[-1], g[:, 2], wtol)
        if len(q) > 1
        else str(max(1, round(np.median(w) * 8)))
    )
    return profile + "\t" + b3.geometry(q)


def run(k):
    base = (root.parent / f"{k}.brush").read_text()
    rows = tsv.parse(base)[2]
    for name, params in [("fine", (0.78, 0.245, 0.18)), ("smooth", (1.45, 0.49, 0.22))]:
        folder = root / name
        folder.mkdir(exist_ok=True)
        text = b3.HEADER + "\n".join(fit(r, *params) for r in rows) + "\n"
        dest = folder / f"{k}.brush"
        dest.write_text(text)
        print(name, k, len(text), flush=True)
        save(folder / f"{k}.png", tsv.image(dest.read_text()))


if __name__ == "__main__":
    for k in sys.argv[1:]:
        run(k)
