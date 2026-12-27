"""Black round-pen strokes, independent normalized width curves (B3)."""

import re
import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator

HEADER = "!!B3 960 4 8\n**W\t**G\n"
MOVE = re.compile(r"[A-Za-z_]|[+-]\d+")


def delta(n):
    if n == 0:
        return "_"
    if abs(n) <= 26:
        return chr((96 if n > 0 else 64) + abs(n))
    return f"{n:+d}"


def geometry(points):
    x, y = points[0]
    tail = "".join(delta(v) for v in np.diff(points, axis=0).flat)
    return f"{x},{y}" + (" " + tail if tail else "")


def anchors(s):
    start, _, tail = s.partition(" ")
    if not re.fullmatch(r"-?\d+,-?\d+", start):
        raise ValueError("Invalid starting point")
    parts = MOVE.findall(tail)
    if "".join(parts) != tail or len(parts) % 2:
        raise ValueError("Invalid delta pair")

    def unit(x):
        if x == "_":
            return 0
        if len(x) > 1:
            return int(x)
        return (ord(x.lower()) - 96) * (1 if x.islower() else -1)

    xy = (
        np.array([*map(int, start.split(",")), *map(unit, parts)], float)
        .reshape(-1, 2)
        .cumsum(0)
        / 4
    )
    if np.any(~np.diff(xy, axis=0).any(axis=1)):
        raise ValueError("Duplicate point")
    return xy


def arclength(p):
    return np.r_[0.0, np.linalg.norm(np.diff(p, axis=0), axis=1).cumsum()]


def curve(xy):
    if len(xy) == 1:
        return xy
    d = arclength(xy)
    steps = np.maximum(3, np.ceil(np.diff(d) / 0.7).astype(int))
    u = np.interp(np.arange(steps.sum() + 1), np.r_[0, steps.cumsum()], d)
    return CubicSpline(d, xy, bc_type="natural")(u)


def profile(s, scale=8):
    parts = s.split()
    if not parts:
        raise ValueError("Missing width")
    nodes = [(0, int(parts[0]))]
    for part in parts[1:-1]:
        pos, w = part.split(":")
        nodes.append((int(pos), int(w)))
    if len(parts) > 1:
        nodes.append((100, int(parts[-1])))
    t, w = np.array(nodes, float).T
    if np.any(np.diff(t) <= 0) or np.any(w <= 0):
        raise ValueError("Invalid profile")
    return t / 100, w / scale


def decode(text):
    if not text.startswith(HEADER):
        raise ValueError("Expected B3 header")
    body = text[len(HEADER) :].splitlines()
    if not body:
        raise ValueError("Empty score")
    for row in body:
        w, g = row.split("\t")
        yield stroke(w, anchors(g))


def stroke(w, points, scale=8):
    t, v = profile(w, scale)
    xy = curve(points)
    if len(t) == 1:
        width = np.full(len(xy), v[0])
    else:
        d = arclength(xy)
        if not d[-1]:
            raise ValueError("Width curve on a single dot")
        width = PchipInterpolator(t, v)(d / d[-1])
    return "000000ff", np.column_stack([xy, width])
