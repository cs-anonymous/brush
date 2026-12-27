"""Readable B2, relaxed Dice targets. Keep reference framing and stroke order."""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import cv2
import numpy as np
from skimage.metrics import structural_similarity
from benchmark import load, metrics, tokens, write_csv, sources
from brush import save
from tsv import image, score, pair, colorcode
from fit_pen import center
from import_art import read_art, encode
from report_tsv import OUT


def preview(a, b):
    # Independent of exact pixel overlap. A diagnostic at a fixed viewing size.
    def small(x):
        return cv2.resize(x, (240, 240), interpolation=cv2.INTER_AREA)

    return round(
        float(
            structural_similarity(small(a), small(b), channel_axis=2, data_range=255)
        ),
        6,
    )


def shorten(points):
    def letter(x):
        return "_" if not x else chr((96 if x > 0 else 64) + abs(x))

    out = ["s", pair(points[0])]
    for (x, y), (a, b) in zip(points, points[1:]):
        if max(abs(x - a), abs(y - b)) <= 26:
            out.append(letter(a - x) + letter(b - y))
        else:
            out.append(pair((a, b)))
    return " ".join(out)


def short_art(geo, defs, g, tol):
    text, n = encode(geo, defs, g, tol)
    lines = []
    for line in text.splitlines():
        if line.startswith(("!", "*")):
            lines.append(line)
            continue
        fields = line.split("\t")
        geom = fields[-1]
        join = geom.startswith("+ ")
        closed = geom.endswith(" z")
        body = geom.removeprefix("+ ").removesuffix(" z")
        if body[0] != "=" and "q" not in body and "c" not in body:
            pts = [
                tuple(map(int, s.split(","))) for s in body.removeprefix("d ").split()
            ]
            if body.startswith("d "):
                pts = np.cumsum(pts, axis=0)
            candidate = ("+ " if join else "") + shorten(pts) + (" z" if closed else "")
            if tokens(candidate) < tokens(geom):
                fields[-1] = candidate
        lines.append("\t".join(fields))
    return "\n".join(lines) + "\n", n


def pen(paths, grid, tol):
    rows = []
    n = 0
    scale = max(grid, 4)
    for rgba, p in paths:
        knots, d, original = center(p, tol, True)
        xy = np.rint(knots[:, :2] * grid).astype(int)
        keep = np.r_[True, (np.diff(xy, axis=0) != 0).any(1)]
        xy = xy[keep]
        n += len(xy)
        whole = " ".join(map(pair, xy))
        moves = [pair(xy[0])]
        for x, y in np.diff(xy, axis=0):
            moves.append(
                (("r" if x > 0 else "l") + str(abs(x)) if x else "")
                + (("d" if y > 0 else "u") + str(abs(y)) if y else "")
            )
        geom = min(whole, " ".join(moves), shorten(xy), key=tokens)
        # The width of a thin stroke matters more than the positional tolerance.
        widths = np.rint(knots[keep, 2] * scale).astype(int).clip(min=1)
        if len(xy) == 1:
            widths = [max(1, round(p[:, 2].max() * scale))]
        elif np.ptp(original[:, 2]) <= max(0.3, np.median(original[:, 2]) * 0.12):
            widths = [max(1, round(np.median(original[:, 2]) * scale))]
        w = " ".join(map(str, widths))
        rows.append(dict(C=colorcode(rgba[:6]), A=str(int(rgba[6:], 16)), G=geom, W=w))
    return score(grid, scale, rows), n


def flatten(paths):
    output = []
    for style, w, join, start, seg in paths:
        pts = [(start.real, start.imag)]
        a = start
        for s in seg:
            if len(s) == 3:
                b, c, d = s
                t = np.linspace(0, 1, 13)[1:]
                v = 1 - t
                p = a * v**3 + 3 * b * v * v * t + 3 * c * v * t * t + d * t**3
                pts.extend(zip(p.real, p.imag))
            elif s:
                pts.append((s[-1].real, s[-1].imag))
            if s:
                a = s[-1]
        pts = np.array(pts, np.float32)
        output.append((style, w, join, pts, not w or not seg[-1]))
    return output


def poly(flat, tol, drop):
    reduced = []
    inside = False
    for style, w, join, p, closed in flat:
        if not join:
            inside = False
        if drop and max(np.ptp(p, axis=0)) < drop:
            continue
        approx = cv2.approxPolyDP(p, tol, closed).reshape(-1, 2)
        if len(approx) < (3 if closed else 2):
            if drop:
                continue
            # Preserve small details through locally reduced simplification.
            for factor in [0.5, 0.25, 0.125, 0.0625, 0.03125]:
                approx = cv2.approxPolyDP(p, tol * factor, closed).reshape(-1, 2)
                if len(approx) >= (3 if closed else 2):
                    break
        start = complex(*approx[0])
        s = [(complex(x, y),) for x, y in approx[1:]]
        if closed:
            s.append(())
        reduced.append((style, w, inside, start, s))
        inside = True
    return reduced


def trial(file_and_name):
    cv2.setNumThreads(1)
    f, name = file_and_name
    folder = OUT / name
    art = f.suffix == ".svg"
    ref = cv2.imread(str(folder / "source.png"))[:, :, ::-1].copy()
    if art:
        paths, defs, _, _ = read_art(f)
        flat = flatten(paths)
    else:
        _, paths, _ = load(f)
    history = []
    if name == "hero":
        # Diagnostic only. Removing every small contour loses eyes and mouth.
        raw, _ = encode(poly(flat, 2.5, 65), defs, 1, 2.5)
        failure = image(raw)
        save(folder / "lost-details.png", failure)
        (folder / "lost-details.tsv").write_text(raw)
        print("Counterexample", tokens(raw), metrics(ref, failure), flush=True)
    budget = 8000 if art else 1024

    def test(g, tol, drop=0, method="spline"):
        if art:
            geo = paths if method == "degree" else poly(flat, tol, drop)
            data, n = short_art(geo, defs, g, tol)
        else:
            data, n = pen(paths, g, tol)
        rec = image(data)
        row = dict(
            name=name,
            kind="art" if art else f.suffix[1:],
            grid=g,
            tol=tol,
            method=method,
            drop=drop,
            points=n,
            paths=len(geo) if art else len(paths),
            tokens=tokens(data),
            preview=preview(ref, rec),
            **metrics(ref, rec),
        )
        history.append((row, data))
        return row

    if art:
        for t in [1, 2, 4, 7, 12, 20, 36, 60, 100]:
            test(1, t, method="degree")
        for t in [
            0.45,
            0.65,
            0.85,
            1,
            1.25,
            1.5,
            2,
            2.5,
            3,
            4,
            5,
            6,
            8,
            10,
            14,
            18,
            24,
            32,
        ]:
            row = test(1, t, method="poly")
            if row["ink_dice"] < 0.80:
                break
        if name == "group":
            for t in [0.4, 0.5, 0.6, 0.7, 0.8, 1, 1.3]:
                test(2, t, method="poly")
        for t in [1.5, 2.5, 3.5, 4.5, 5.5, 6, 7, 9, 13]:
            for drop in [2, 5, 10, 16, 22] if name != "group" else [2, 5, 10]:
                row = test(1, t, drop, "draft")
                if row["tokens"] <= budget:
                    break
    else:
        for t in [
            45,
            25,
            16,
            10,
            7,
            5,
            4,
            3.25,
            2.5,
            2,
            1.6,
            1.25,
            1,
            0.8,
            0.65,
            0.5,
            0.4,
            0.32,
            0.25,
            0.19,
            0.15,
            0.11,
            0.08,
            0.052,
            0.03,
        ]:
            g = max(1, round(1.8 / t))
            row = test(g, t)
            if g == 2 or (g == 1 and t < 3):
                test(1 if g == 2 else 2, t)
    out = []
    # Keep identical path count in threshold comparisons. Only the separate
    # budget stress test may discard contours. No other metric breaks ties.
    retained = [(r, t) for r, t in history if r["method"] != "draft"]
    for label, field, limit in [
        ("90", "ink_dice", 0.90),
        ("95", "ink_dice", 0.95),
        ("small", "preview", 0.94),
        ("budget", None, None),
    ]:
        if field:
            pool = [(r, t) for r, t in retained if r[field] >= limit]
            if not pool:
                raise ValueError(f"No match {name} {label}")
            r, text = min(pool, key=lambda x: x[0]["tokens"])
        else:
            pool = [(r, t) for r, t in history if r["tokens"] <= budget]
            if not pool:
                continue
            r, text = max(pool, key=lambda x: x[0]["preview"])
        (folder / (label + ".tsv")).write_text(text)
        save(folder / (label + ".png"), image(text))
        out.append(dict(tier=label, **r))
    print(
        name,
        [(o["tier"], o["tokens"], o["ink_dice"], o["preview"]) for o in out],
        flush=True,
    )
    return out, [r for r, t in history]


if __name__ == "__main__":
    files = [(f, f.stem) for f in sorted(Path("samples/art").glob("*.svg"))] + list(
        sources(Path("samples"))
    )
    with ProcessPoolExecutor(max_workers=9) as pool:
        rows = list(pool.map(trial, files))
    write_csv(OUT / "light.csv", [r for chosen, _ in rows for r in chosen])
    write_csv(OUT / "sweep.csv", [r for _, trials in rows for r in trials])
