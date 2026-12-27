"""B2 closed contours and outlined paths, rendered with Cairo directly."""

import cairocffi as ca
import numpy as np
from tsv import point, rgb, SIDE, expand_short


def paint(data):
    kind, extend, mat, geometry, *stops = data.split()
    ctor = {"linear": ca.LinearGradient, "radial": ca.RadialGradient}[kind]
    obj = ctor(*map(float, geometry.split(",")))
    obj.set_extend(int(extend))
    obj.set_matrix(ca.Matrix(*map(float, mat.split(","))))
    for stop in stops:
        obj.add_color_stop_rgba(*map(float, stop.split(",")))
    return obj


def surface_rgb(s):
    s.flush()
    return (
        np.frombuffer(s.get_data(), np.uint8).reshape(SIDE, SIDE, 4)[:, :, 2::-1].copy()
    )


def add_path(c, geom, g):
    close = geom.endswith(" z")
    words = iter(
        (expand_short(geom.removesuffix(" z")) + (" z" if close else "")).split()
    )
    start = next(words)
    delta = start == "d"
    if delta:
        start = next(words)
    x, y = point(start)
    c.move_to(x / g, y / g)
    for word in words:
        if word == "z":
            c.close_path()
            continue
        kind = word[0]
        size = {"c": 3, "q": 2}.get(kind, 1)
        p = []
        x0, y0 = x / g, y / g
        for k in range(size):
            a, b = point(next(words) if k else word[1:] if size > 1 else word)
            x, y = (x + a, y + b) if delta else (a, b)
            p.extend([x / g, y / g])
        if size == 1:
            c.line_to(*p)
        elif size == 2:
            a, b, x1, y1 = p
            c.curve_to(
                (x0 + 2 * a) / 3,
                (y0 + 2 * b) / 3,
                (x1 + 2 * a) / 3,
                (y1 + 2 * b) / 3,
                x1,
                y1,
            )
        else:
            c.curve_to(*p)


def draw(rows, defs, g, scale):
    s = ca.ImageSurface(ca.FORMAT_ARGB32, SIDE, SIDE)
    c = ca.Context(s)
    c.set_source_rgb(1, 1, 1)
    c.paint()
    for i, r in enumerate(rows):
        if r["G"].startswith("+ "):
            if i == 0 or any(r[k] != rows[i - 1][k] for k in ("B", "C", "W", "A")):
                raise ValueError("Compound contours must share style")
            geom = r["G"][2:]
        else:
            geom = r["G"]
        add_path(c, geom, g)
        if i + 1 < len(rows) and rows[i + 1]["G"].startswith("+ "):
            continue
        if r["C"].startswith("$"):
            c.set_source(paint(defs[r["C"]]))
        else:
            c.set_source_rgba(*(v / 255 for v in rgb(r["C"])), int(r["A"]) / 255)
        mode = r["B"]
        if mode in ("fill", "even"):
            c.set_fill_rule(int(mode == "even"))
            c.fill()
        elif mode.startswith("line"):
            c.set_line_cap(int(mode[4]))
            c.set_line_join(int(mode[5]))
            c.set_line_width(int(r["W"]) / scale)
            c.stroke()
        else:
            raise ValueError("Unsupported mode or mixed pen/contour score")
    return surface_rgb(s)
