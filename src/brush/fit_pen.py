"""Quantize the centerline separately from a piecewise-linear width profile."""

import numpy as np
import cv2
from tsv import pair, score, colorcode
from scipy.interpolate import CubicSpline


def center(path, tol, prune):
    # Correct for travel along the tangent before splitting an interval.
    d = np.r_[0.0, np.linalg.norm(np.diff(path[:, :2], axis=0), axis=1).cumsum()]
    keep = np.r_[True, np.diff(d) > 1e-8]
    d, path = d[keep], path[keep]
    if d[-1] < tol * 0.15:
        return path[:1], d[:1], path[:1]
    ix = np.array([0, len(d) - 1])
    for _ in range(36):
        p = path[ix, :2]
        dist = np.r_[0.0, np.linalg.norm(np.diff(p, axis=0), axis=1).cumsum()]
        if np.min(np.diff(dist)) < 1e-9:
            ix = np.unique(np.r_[ix, (ix[:-1] + ix[1:]) // 2])
            if len(ix) == len(d):
                break
            continue
        f = CubicSpline(dist, p, bc_type="natural")
        t = np.interp(d, d[ix], dist)
        err = path[:, :2] - f(t)
        if len(ix) > 2:
            v = f(t, 1)
            h = (err * v).sum(1) / np.maximum((v * v).sum(1), 1e-9)
            t2 = np.clip(t + h, 0, dist[-1])
            err2 = path[:, :2] - f(t2)
            err = np.minimum((err**2).sum(1), (err2**2).sum(1))
        else:
            err = (err**2).sum(1)
        err[ix] = 0
        candidates = np.flatnonzero(np.maximum.reduceat(err, ix) > tol**2)
        if not len(candidates):
            break
        add = [ix[k] + err[ix[k] : ix[k + 1]].argmax() for k in candidates]
        ix = np.sort(np.r_[ix, add])
    # Batch-test deleting alternating interior points. Rank by how accurately
    # their neighbours predict the omitted point, using normal deviation.
    if prune and len(ix) > 4:
        candidates = []
        for parity in [1, 2]:
            test = ix[parity:-1:2]
            subset = np.setdiff1d(ix, test, assume_unique=True)
            pp = path[subset, :2]
            sd = np.r_[0.0, np.linalg.norm(np.diff(pp, axis=0), axis=1).cumsum()]
            if np.min(np.diff(sd)) < 1e-9:
                continue
            pred = CubicSpline(sd, pp, bc_type="natural")
            tt = np.interp(d[test], d[subset], sd)
            v = pred(tt, 1)
            err = path[test, :2] - pred(tt)
            dt = (v * err).sum(1) / np.maximum(1e-9, (v * v).sum(1))
            e = np.linalg.norm(
                path[test, :2] - pred(np.clip(tt + dt, 0, sd[-1])), axis=1
            )
            candidates.extend(
                (val, 2 * k + parity) for k, val in enumerate(e) if val < tol * 0.65
            )
        remove = set()
        for val, k in sorted(candidates):
            if k - 1 not in remove and k + 1 not in remove:
                remove.add(k)
        ix = np.delete(ix, sorted(remove))
    return path[ix], d, path


def profile(d, w, scale, tol):
    # RDP on a stretched horizontal axis approximates max vertical deviation.
    if np.ptp(w) <= tol * 2:
        return str(max(1, round(np.median(w) * scale)))
    a = np.column_stack((d / d[-1] * 1e5, w)).astype(np.float32)
    b = cv2.approxPolyDP(a, tol, False).reshape(-1, 2)
    points = {round(float(x) / 100): max(1, round(float(y) * scale)) for x, y in b}
    return "~ " + " ".join(f"{x}:{y}" for x, y in points.items())


def encode(paths, grid, tol, cost, prune=True):
    scale = max(8, grid)
    rows = []
    total = 0
    for rgba, p in paths:
        knots, d, path = center(p, tol, prune)
        xy = np.rint(knots[:, :2] * grid).astype(int)
        keep = np.r_[True, (np.diff(xy, axis=0) != 0).any(1)]
        xy = xy[keep]
        total += len(xy)
        absolute = " ".join(map(pair, xy))
        delta = "d " + pair(xy[0]) + " " + " ".join(map(pair, np.diff(xy, axis=0)))
        moves = [pair(xy[0])]
        for x, y in np.diff(xy, axis=0):
            moves.append(
                (("r" if x > 0 else "l") + str(abs(x)) if x else "")
                + (("d" if y > 0 else "u") + str(abs(y)) if y else "")
            )
        g = min([absolute, " ".join(moves), delta], key=cost)
        widths = np.maximum(1, np.rint(knots[keep, 2] * scale).astype(int))
        w = " ".join(map(str, widths))
        if len(xy) == 1:
            w = str(max(1, round(p[:, 2].max() * scale)))
        else:
            sparse = profile(d, path[:, 2], scale, tol * 1.25)
            if not sparse.startswith("~") or cost(sparse) < cost(w):
                w = sparse
            else:
                # Width can need detail even on a two-point straight line.
                pos = np.r_[
                    0.0, np.linalg.norm(np.diff(knots[:, :2], axis=0), axis=1).cumsum()
                ][keep]
                err = abs(
                    np.interp(d * pos[-1] / d[-1], pos, widths / scale) - path[:, 2]
                )
                if err.max() > max(2 * tol, 1 / scale):
                    w = sparse
        rows.append(dict(C=colorcode(rgba[:6]), A=str(int(rgba[6:], 16)), G=g, W=w))
    return score(grid, scale, rows), total
