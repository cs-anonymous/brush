"""B6: digit-prefixed signed letter displacements and 1/32 pixel widths."""

import re
import numpy as np
from scipy.interpolate import CubicSpline
import b3

SCALE = 32


def header(base):
    if base not in (20, 26):
        raise ValueError("Unsupported alphabet")
    return f"!!B6\t960\t4\t{SCALE}\t{base}\n**W\t**O\t**G\n"


def delta(x, base):
    if x == 0:
        return "_"
    n, r = divmod(abs(int(x)) - 1, base)
    if n > 9:
        raise ValueError("Carry exceeds 9")
    return (str(n) if n else "") + chr((97 if x > 0 else 65) + r)


def geometry(points, base):
    return f"{points[0, 0]},{points[0, 1]}\t" + "".join(
        delta(x, base) for x in np.diff(points, axis=0).flat
    )


def anchors(origin, tail, base):
    if not re.fullmatch(r"-?[0-9]+,-?[0-9]+", origin):
        raise ValueError("Invalid origin")
    values = list(map(int, origin.split(",")))
    i = 0
    while i < len(tail):
        if tail[i] == "_":
            values.append(0)
            i += 1
            continue
        carry = 0
        if "1" <= tail[i] <= "9":
            carry = int(tail[i])
            i += 1
        if i >= len(tail) or not (tail[i].isascii() and tail[i].isalpha()):
            raise ValueError("Expected one signed letter")
        c = tail[i]
        v = ord(c.lower()) - 96
        if v > base:
            raise ValueError("Letter outside alphabet")
        values.append((carry * base + v) * (1 if c.islower() else -1))
        i += 1
    if len(values) % 2:
        raise ValueError("Incomplete pair")
    steps = np.array(values).reshape(-1, 2)
    if not steps[1:].any(axis=1).all():
        raise ValueError("Zero step")
    return np.cumsum(steps, axis=0) / 4


def split(points, base):
    # Bounds apply independently to x and y, both signs included.
    limit = 10 * base
    sizes = np.abs(np.diff(points, axis=0)).max(axis=1)
    if not np.any(sizes > limit):
        return points
    d = b3.arclength(points)
    f = CubicSpline(d, points, bc_type="natural")
    out = [points[:1]]
    for i, size in enumerate(sizes):
        if size <= limit:
            out.append(points[i + 1 : i + 2])
            continue
        n = int(np.ceil(size / limit))
        while True:
            p = np.rint(f(np.linspace(d[i], d[i + 1], n + 1))).astype(int)
            diff = np.diff(p, axis=0)
            if np.abs(diff).max() <= limit:
                out.append(p[1:][diff.any(axis=1)])
                break
            n += 1
    return np.concatenate(out)


def decode(text):
    first, fields, *lines = text.splitlines()
    base = int(first.split("\t")[-1])
    if first + "\n" + fields + "\n" != header(base) or not lines:
        raise ValueError("Invalid B6 header")
    for line in lines:
        w, origin, g = line.split("\t")
        if not re.fullmatch(r"[0-9]+(?:,[0-9]+:[0-9]+)*,[0-9]+|[0-9]+", w):
            raise ValueError("Bad width")
        yield b3.stroke(w.replace(",", " "), anchors(origin, g, base), SCALE)
