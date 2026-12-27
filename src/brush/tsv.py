"""Brush B2. Read/write the TSV score and render it without SVG or a model."""

import argparse
import re
from pathlib import Path

import numpy as np
from scipy.interpolate import CubicSpline
from brush import SIDE, render, save

DEFAULTS = dict(B="pen", C="000", W="1", A="255", R="0")


def score(grid, scale, rows, definitions=()):
    """Omit default columns and inherit repeated values. Geometry never inherits."""
    cols = [k for k, v in DEFAULTS.items() if any(r.get(k, v) != v for r in rows)]
    cols.append("G")
    out = [
        f"!!B2 {SIDE} {grid} {scale}",
        *definitions,
        "\t".join("**" + k for k in cols),
    ]
    last = {}
    for r in rows:
        fields = []
        for k in cols:
            val = r.get(k, DEFAULTS.get(k))
            fields.append("." if k != "G" and val == last.get(k) else val)
            last[k] = val
        out.append("\t".join(fields))
    return "\n".join(out) + "\n"


def parse(text):
    head, *body = text.splitlines()
    version, side, grid, scale = head.split()
    grid, scale = int(grid), int(scale)
    if version not in ("!!B2", "!!B2K") or int(side) != SIDE or min(grid, scale) <= 0:
        raise ValueError("Bad Brush header")
    state, rows, cols, defs = {}, [], [], {}
    for n, line in enumerate(body, 2):
        if line.startswith("!!paint "):
            _, name, data = line.split(" ", 2)
            defs[name] = data
        elif line.startswith("**"):
            cols = [s.removeprefix("**") for s in line.split("\t")]
            if (
                len(set(cols)) != len(cols)
                or "G" not in cols
                or set(cols) - set(DEFAULTS) - {"G"}
            ):
                raise ValueError("Bad columns")
        else:
            fields = line.split("\t")
            if len(fields) != len(cols) or not cols:
                raise ValueError(f"Row {n}: expected {len(cols)} fields")
            for k, v in zip(cols, fields):
                if v == ".":
                    if k == "G" or k not in state:
                        raise ValueError(f"Row {n}: no inherited {k}")
                else:
                    state[k] = v
            if state.get("R", "0") != "0":
                raise ValueError("B2 round pen has no rotation")
            if state["G"] in ("=", "=z"):
                if not rows or rows[-1]["G"].startswith("+ "):
                    raise ValueError("Expected previous independent contour")
                state["G"] = rows[-1]["G"].removesuffix(" z") + (
                    " z" if state["G"] == "=z" else ""
                )
            if version == "!!B2K" and (
                cols not in (["W", "G"], ["G"]) or not state["G"].startswith("k ")
            ):
                raise ValueError("Expected a black corner spline")
            rows.append(DEFAULTS | state)
    if not rows:
        raise ValueError("Empty score")
    return grid, scale, rows, defs


def rgb(hexcode):
    if len(hexcode) == 3:
        hexcode = "".join(c * 2 for c in hexcode)
    if len(hexcode) != 6:
        raise ValueError("Expected RGB")
    return bytes.fromhex(hexcode)


def colorcode(hexdigits):
    return hexdigits[::2] if hexdigits[::2] == hexdigits[1::2] else hexdigits


def pair(p):
    return f"{p[0]},{p[1]}"


def point(s):
    x, y = s.split(",")
    return int(x), int(y)


def expand_short(geom):
    """An optional pair of signed letters replaces a short relative movement."""
    words = geom.split()
    if words[0] != "s":
        return geom
    prev = point(words[1])
    result = [words[1]]

    def signed(c):
        return 0 if c == "_" else (ord(c.lower()) - 96) * (1 if c.islower() else -1)

    for token in words[2:]:
        if re.fullmatch("[a-zA-Z_]{2}", token):
            prev = tuple(x + signed(c) for x, c in zip(prev, token))
        else:
            prev = point(token)
        result.append(pair(prev))
    return " ".join(result)


def anchors(row, grid):
    # The first coordinate is absolute in both modes.
    words = expand_short(row["G"]).split()
    delta = words[0] == "d"
    if len(words) > 1 and words[1][0] in "lrud":
        pts = [point(words[0])]
        for word in words[1:]:
            h, x, v, y = re.fullmatch(
                r"(?:([lr])([0-9]+))?(?:([ud])([0-9]+))?", word
            ).groups()
            pts.append(
                (
                    int(x or 0) * (-1 if h == "l" else 1),
                    int(y or 0) * (-1 if v == "u" else 1),
                )
            )
        xy = np.array(pts, dtype=float)
        delta = True
    else:
        xy = np.array([point(s) for s in words[int(delta) :]], dtype=float)
    if delta:
        xy = xy.cumsum(0)
    return xy / grid


def corner_pen(row, grid, scale):
    """Uniform cubic spline approximation split at declared corners."""
    words = row["G"].split()[1:]
    closed = words[-1] == "z"
    if closed:
        words.pop()
    xy = np.array([point(s.rstrip("!")) for s in words], float) / grid
    corners = np.array([s.endswith("!") for s in words])
    w = np.broadcast_to(np.array(row["W"].split(), float) / scale, (len(xy),))
    if len(xy) < 2 or np.any(w <= 0):
        raise ValueError("Bad spline")
    if closed:
        start = corners.argmax()
        xy = np.roll(xy, -start, axis=0)
        corners = np.roll(corners, -start)
        w = np.roll(w, -start)
        xy = np.vstack([xy, xy[0]])
        w = np.r_[w, w[0]]
        corners = np.r_[corners, corners[0]]
    cuts = np.unique(np.r_[0, np.flatnonzero(corners), len(xy) - 1])
    samples = []
    for i, j in zip(cuts, cuts[1:]):
        v = xy[i : j + 1]
        u = np.arange(len(v))
        spline = CubicSpline(
            u, v, bc_type="periodic" if closed and not corners.any() else "natural"
        )
        steps = np.maximum(
            2, np.ceil(np.linalg.norm(np.diff(v, axis=0), axis=1)).astype(int)
        )
        t = np.interp(np.arange(steps.sum() + 1), np.r_[0, steps.cumsum()], u)
        samples.append(np.column_stack([spline(t), np.interp(t, u, w[i : j + 1])]))
    return "000000ff", np.vstack(samples)


def pen(row, grid, scale):
    if row["G"].startswith("k "):
        return corner_pen(row, grid, scale)
    xy = anchors(row, grid)
    d = np.r_[0.0, np.linalg.norm(np.diff(xy, axis=0), axis=1).cumsum()]
    keep = np.r_[True, np.diff(d) > 0]
    xy, d = xy[keep], d[keep]
    if len(d) == 1:
        t = d
    else:
        steps = np.maximum(2, np.ceil(np.diff(d) / 1.5).astype(int))
        t = np.interp(np.arange(1 + steps.sum()), np.r_[0, steps.cumsum()], d)
        xy = CubicSpline(d, xy, bc_type="natural")(t)
    w = row["W"].split()
    if w[0] == "~":
        knots = [point(p.replace(":", ",")) for p in w[1:]]
        u, v = zip(*knots)
        if u[0] != 0 or u[-1] != 1000 or min(np.diff(u)) <= 0:
            raise ValueError("Profile needs ascending 0..1000")
        width = np.interp(t, np.array(u) * d[-1] / 1000, v)
    elif len(w) == 1:
        width = np.full_like(t, int(w[0]))
    else:
        if len(w) != len(keep):
            raise ValueError("One width per point or use ~")
        width = np.interp(t, d, np.array(w, int)[keep])
    if np.any(width <= 0):
        raise ValueError("Width must be positive")
    color = (rgb(row["C"]) + bytes([int(row["A"])])).hex()
    return color, np.column_stack((xy, width / scale))


def image(text):
    if text.startswith("!!B6\t"):
        from b6 import decode

        return render(decode(text))
    if text.startswith("!!B5\t"):
        from b5 import decode

        return render(decode(text))
    if text.startswith("!!B4 "):
        from b4 import decode

        return render(decode(text))
    if text.startswith("!!B3 "):
        from b3 import decode
        return render(decode(text))
    g, q, rows, defs = parse(text)
    if all(r["B"] == "pen" for r in rows):
        return render(pen(r, g, q) for r in rows)
    from contours import draw

    return draw(rows, defs, g, q)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("score", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, image(args.score.read_text()))
