"""Import the pinned, trusted art samples only. Capture resolved paths before rasterization."""

import math
from unittest.mock import patch
from cairosvg.surface import PNGSurface
from cairosvg.parser import Tree
import cairocffi as ca
from contours import surface_rgb
from tsv import score, pair, SIDE, colorcode


def gradient(ctx, src):
    inv = ctx.get_matrix()
    inv.invert()
    mat = inv.multiply(src.get_matrix())
    if isinstance(src, ca.LinearGradient):
        kind, params = "linear", src.get_linear_points()
    else:
        kind, params = "radial", src.get_radial_circles()

    def group(p):
        return ",".join(f"{x:.9g}" for x in p)

    return " ".join(
        [
            kind,
            str(src.get_extend()),
            group(mat),
            group(params),
            *map(group, src.get_color_stops()),
        ]
    )


def read_art(file):
    paths, defs = [], {}

    class Capture(ca.Context):
        def fill_preserve(self):
            self.record(True)
            super().fill_preserve()

        def stroke(self):
            self.record(False)
            super().stroke()

        def record(self, fill):
            src = self.get_source()
            w = 0
            if isinstance(src, ca.SolidPattern):
                r, g, b, a = src.get_rgba()
                if a == 0:
                    return
                color = colorcode(bytes(round(v * 255) for v in (r, g, b)).hex())
            else:
                color = defs.setdefault(gradient(self, src), f"${len(defs)}")
                a = 1
            if fill:
                mode = ("fill", "even")[self.get_fill_rule()]
            else:
                if not self.get_line_width():
                    return
                m = self.get_matrix()
                w = self.get_line_width() * math.sqrt(abs(m.xx * m.yy - m.xy * m.yx))
                mode = f"line{self.get_line_cap()}{self.get_line_join()}"
                assert not self.get_dash()[0]
            self.save()
            self.identity_matrix()
            subpaths = []
            for k, coords in self.copy_path():
                if k == ca.PATH_MOVE_TO:
                    subpaths.append([complex(*coords), []])
                elif k == ca.PATH_CLOSE_PATH:
                    subpaths[-1][1].append(())
                else:
                    subpaths[-1][1].append(
                        tuple(complex(x, y) for x, y in zip(coords[::2], coords[1::2]))
                    )
            self.restore()
            count = 0
            for start, seg in subpaths:
                if not any(seg):
                    continue
                paths.append(
                    (
                        dict(B=mode, C=color, A=str(round(255 * a))),
                        w,
                        count > 0,
                        start,
                        seg,
                    )
                )
                count += 1

    with patch.object(ca, "Context", Capture):
        ref = PNGSurface(
            Tree(bytestring=file.read_bytes()),
            None,
            96,
            output_width=SIDE,
            output_height=SIDE,
            background_color="white",
        )
    n = sum(1 + sum(map(len, seg)) for _, _, _, _, seg in paths)
    return (
        paths,
        [f"!!paint {v} {k}" for k, v in defs.items()],
        surface_rgb(ref.cairo),
        n,
    )


def line_error(a, b, c):
    v = c - a
    t = ((b - a) * v.conjugate()).real / (abs(v) ** 2) if v else 0
    return abs(b - a - v * min(1, max(0, t)))


def reduce_degree(start, seg, tol):
    # A cubic may be almost straight or quadratic. At t=.5 the quadratic
    # matches exactly; remaining maximum deviation is |third difference|/sqrt(432).
    if tol is None:
        yield from seg
        return
    a = start
    for s in seg:
        if len(s) == 3:
            b, c, d = s
            if max(line_error(a, b, d), line_error(a, c, d)) <= tol:
                s = (d,)
            elif abs(d - 3 * c + 3 * b - a) <= tol * math.sqrt(432):
                s = ((3 * b + 3 * c - a - d) / 4, d)
        if s:
            a = s[-1]
        yield s


def encode(paths, defs, grid, tol, reuse=True):
    scale = max(grid, 16)
    rows = []
    total = 0
    previous = None
    for style, w, join, start, seg in paths:
        prior = total
        absolute, relative = [], ["d"]
        x = y = 0
        for s in [(start,), *reduce_degree(start, seg, tol)]:
            if not s:
                if w:
                    absolute.append("z")
                    relative.append("z")
                continue
            code = ["", "", "q", "c"][len(s)]
            for p in s:
                a, b = round(p.real * grid), round(p.imag * grid)
                absolute.append(code + pair((a, b)))
                relative.append(code + pair((a - x, b - y)))
                x, y = a, b
                total += 1
                code = ""

        # Each field of 1..3 digits costs one o200k token; avoid a long
        # delta chain when the shorter literal notation will do.
        def price(words):
            return sum(
                (len(word.lstrip("cq").replace("-", "").split(",")[0]) + 2) // 3
                + (len(word.split(",")[-1].lstrip("-")) + 2) // 3
                for word in words
            )

        geometry = " ".join(min([absolute, relative], key=price))
        key = geometry.removesuffix(" z")
        if reuse and not join and previous == key:
            geometry = "=z" if geometry.endswith(" z") else "="
            total = prior
        previous = None if join else key
        row = style | dict(G=("+ " if join else "") + geometry)
        if w:
            row["W"] = str(max(1, round(w * scale)))
        rows.append(row)
    return score(grid, scale, rows, defs), total
