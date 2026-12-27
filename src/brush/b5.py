"""B5: bounded, sign-by-case delta pairs with unary carries."""

import re

import numpy as np
from scipy.interpolate import CubicSpline

import b3

HEADER = "!!B5\t960\t4\t8\n**W\t**G\n"
LIMIT = 78
ORIGIN = re.compile(r"(-?[0-9]+),(-?[0-9]+)")
COMPONENT = re.compile(r"_|\+{0,2}[A-Za-z]")


def delta(x):
    if not -LIMIT <= x <= LIMIT:
        raise ValueError("Too many carries")
    if x == 0:
        return "_"
    q, r = divmod(abs(int(x)) - 1, 26)
    return "+" * q + chr((97 if x > 0 else 65) + r)


def read(token):
    if not COMPONENT.fullmatch(token):
        raise ValueError("Invalid component")
    if token == "_":
        return 0
    c = token[-1]
    return (26 * (len(token) - 1) + ord(c.lower()) - 96) * (1 if c.islower() else -1)


def check(x, y):
    if not 0 < x * x + y * y <= LIMIT**2:
        raise ValueError("Zero or overlong step")


def anchors(g):
    origin = ORIGIN.match(g)
    if not origin:
        raise ValueError("Invalid origin")
    steps = [tuple(map(int, origin.groups()))]
    i = origin.end()
    while i < len(g):
        pair = []
        for _ in range(2):
            m = COMPONENT.match(g, i)
            if not m:
                raise ValueError("Invalid delta pair")
            pair.append(read(m.group()))
            i = m.end()
        check(*pair)
        steps.append(pair)
    return np.cumsum(steps, axis=0) / 4


def geometry(points):
    words = [f"{points[0, 0]},{points[0, 1]}"]
    for x, y in np.diff(points, axis=0):
        check(int(x), int(y))
        words.append(delta(x) + delta(y))
    return "".join(words)


def split(points):
    """Insert grid points sampled from the original spline only on long chords."""
    d = b3.arclength(points)
    if not np.any(np.diff(d) > LIMIT):
        return points
    f = CubicSpline(d, points, bc_type="natural")
    parts = [points[:1]]
    for i, length in enumerate(np.diff(d)):
        if length <= LIMIT:
            parts.append(points[i + 1 : i + 2])
            continue
        n = int(np.ceil(length / LIMIT))
        while True:
            p = np.rint(f(np.linspace(d[i], d[i + 1], n + 1))).astype(int)
            if np.max(np.linalg.norm(np.diff(p, axis=0), axis=1)) <= LIMIT:
                parts.append(p[1:][np.diff(p, axis=0).any(axis=1)])
                break
            n += 1
    return np.concatenate(parts)


def decode(text):
    if not text.startswith(HEADER):
        raise ValueError("Expected B5 header")
    rows = text[len(HEADER) :].splitlines()
    if not rows:
        raise ValueError("Empty score")
    for line in rows:
        w, g = line.split("\t")
        if not re.fullmatch(r"[0-9]+(?:,[0-9]+:[0-9]+)*,[0-9]+|[0-9]+", w):
            raise ValueError("Invalid width")
        yield b3.stroke(w.replace(",", " "), anchors(g))
