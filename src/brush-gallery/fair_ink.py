"""Refit B6A centre lines on a regular arc-length grid, keeping pressure independent."""

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.interpolate import CubicSpline
from scipy.spatial import cKDTree

from compress import b3, b6


def sample(points):
    path = b3.curve(points)
    d = b3.arclength(path)
    if d[-1] < 1:
        return path[[0, -1]] if d[-1] else path[:1]
    u = np.linspace(0, d[-1], int(np.ceil(d[-1])) + 1)
    return np.stack([np.interp(u, d, c) for c in path.T], axis=1)


def crossings(samples):
    xy = np.vstack(samples)
    ids = np.repeat(np.arange(len(samples)), list(map(len, samples)))
    a, b = cKDTree(xy).query_pairs(2.4, output_type="ndarray").T
    cross = ids[a] != ids[b]
    near = np.zeros(len(xy), bool)
    near[a[cross]] = near[b[cross]] = True
    return np.split(near, np.cumsum(list(map(len, samples)))[:-1])


def fair(samples, near):
    # Reflect with odd symmetry so a straight line stays straight up to both ends.
    if len(samples) < 7:
        return samples

    def blur(sigma):
        pad = int(np.ceil(4 * sigma))
        a = np.pad(samples, ((pad, pad), (0, 0)), mode="reflect", reflect_type="odd")
        return gaussian_filter1d(a, sigma, axis=0)[pad:-pad]

    weight = np.minimum(1, gaussian_filter1d(near.astype(float), 3) * 2)[:, None]
    detail = blur(2.1)
    broad = blur(4.6)
    # Attenuate smoothing at persistent corners. A short detour near a
    # crossing has nearly parallel tangents when viewed at this scale.
    t = np.gradient(broad, axis=0)
    speed = np.linalg.norm(t, axis=1, keepdims=True)
    weight *= np.clip((speed - 0.60) / 0.32, 0, 1)
    shift = detail + weight * (broad - detail) - samples
    limit = 0.78 + weight * 1.05
    return samples + shift * np.minimum(
        1, limit / np.maximum(np.linalg.norm(shift, axis=1, keepdims=True), 1e-8)
    )


def anchors(p, tol=0.48):
    # Grow the interpolation set at the worst residual of each interval.
    # Test the quantized curve itself, including the natural end condition.
    if len(p) < 2:
        return np.rint(p * 4).astype(int)
    d = b3.arclength(p)
    rounded = np.rint(p * 4).astype(int)
    idx = np.array([0, len(p) - 1])
    if np.array_equal(rounded[0], rounded[-1]):
        idx = np.unique(np.rint(np.linspace(0, len(p) - 1, 4)).astype(int))
    for _ in range(12):
        q = rounded[idx]
        s = b3.arclength(q / 4)
        if np.any(np.diff(s) == 0):
            break
        z = CubicSpline(s, q / 4, bc_type="natural")(np.interp(d, d[idx], s))
        err = np.linalg.norm(z - p, axis=1)
        new = []
        for a, b in zip(idx, idx[1:]):
            if b - a <= 1:
                continue
            j = a + 1 + err[a + 1 : b].argmax()
            if (
                err[j] > tol
                and np.any(rounded[j] != rounded[a])
                and np.any(rounded[j] != rounded[b])
            ):
                new.append(j)
        if not new:
            break
        idx = np.sort(np.r_[idx, new])
    q = rounded[idx]
    q = q[np.r_[True, np.any(np.diff(q, axis=0), axis=1)]]
    return b6.split(q, 26)


def refit(code):
    header, cols, *lines = code.splitlines()
    rows = [row.split("\t") for row in lines]
    orig = [b6.anchors(o, g, 26) for _, o, g in rows]
    sampled = [sample(p) for p in orig]
    output = [header, cols]
    for (w, origin, g), p, x, mask in zip(rows, orig, sampled, crossings(sampled)):
        if len(x) < 7 or len(p) <= 2:
            output.append("\t".join([w, origin, g]))
            continue
        q = anchors(fair(x, mask))
        # No control-point explosion to approximate the old jitter.
        if len(q) > len(p):
            q = anchors(fair(x, mask), 0.70)
        if len(q) > len(p) or len(q) < 2:
            output.append("\t".join([w, origin, g]))
        else:
            output.append(w + "\t" + b6.geometry(q, 26))
    return "\n".join(output) + "\n"
