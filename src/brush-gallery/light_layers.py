"""Vectorize extracted ink and albedo with two independent source-over light passes."""

import argparse
import json
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor
from functools import partial

from clean_input import faces
from planar import union_rings as union_rings
from layered import prediction
from shared import (
    Image,
    N,
    alpha,
    b6,
    color,
    contours,
    grid,
    here,
    line,
    mesh,
    np,
    out,
    paint_fit,
    partition,
    source,
)

dest = out.parent / "brush-light"


def geometry(m, passes):
    # One subdivision for the entire project. New lighting borders never
    # force an extra base paint, even when they split a region in two.
    labels, inverse = np.unique(
        np.stack([p[0] for p in passes.values()], axis=1), axis=0, return_inverse=True
    )
    nodes, edges, rings, _ = contours(m, inverse.ravel(), len(labels))
    obj = dict(nodes=nodes, edges=edges)
    for column, (key, (_, paints)) in enumerate(passes.items()):
        merged = union_rings(rings, labels[:, column], len(paints))
        for paint, shape in zip(paints, merged):
            paint[1] = shape
            for ring in shape:
                for a, b in zip(ring, ring[1:] + ring[:1]):
                    assert (
                        edges[abs(a) - 1][int(a > 0)] == edges[abs(b) - 1][int(b < 0)]
                    )
        obj[key] = paints
    return obj


def pixels(groups, box, confidence):
    x, y, right, _ = box
    for ix in groups:
        yy, xx = np.divmod(ix, right - x)
        key = (yy + y, xx + x)
        xy = np.column_stack(key[::-1]) + 0.5
        yield key, xy, confidence[key].astype(float)


def base_pass(m, flat, box):
    labels, groups, _ = partition(m, flat, box, 60000)
    paints = []
    base = flat.astype(float)
    for key, xy, confidence in pixels(groups, box, m[4]):
        solid, axis = paint_fit(xy, base[key], confidence)
        paint = [solid, []]
        if axis:
            paint.append(axis)
        paints.append(paint)
        base[key] = prediction(paint, xy)
    return (labels, paints), base


def fit_overlay(xy, base, delta, confidence):
    """Fit D = opacity * (paint - base). Prefer transparency at similar error."""
    w = 0.5 + confidence
    weight = w.sum()
    energy = w @ np.sum(delta**2, axis=1)
    minimum = max(3400, 19 * weight)
    if energy <= minimum:
        return None
    mean = w @ delta / weight
    w *= 1 / np.sqrt(1 + np.mean((delta - mean) ** 2, axis=1) / 625)
    w /= w.sum()
    b, d = w @ base, w @ delta
    best = (w @ np.sum(delta**2, axis=1) - minimum / weight, None)

    def candidate(t=None, axis=None):
        nonlocal best
        # For a given axis, project both fields onto the same linear basis.
        # Only the single opacity remains unknown. The minimum opacity that
        # keeps both endpoints in gamut bounds the unclipped solution.
        B, D = b[None], d[None]
        cost = 0
        if t is not None:
            mid = w @ t
            u = (t - mid) * w
            slopes = (u @ np.column_stack([base, delta])) / max(u @ t, 1e-8)
            ends = np.array([-mid, 1 - mid])[:, None] * slopes
            B, D = B + ends[:, :3], D + ends[:, 3:]
            cost = max(10, 6500 / weight)
        need = np.max(
            np.where(D < 0, -D / np.maximum(B, 1), D / np.maximum(255 - B, 1))
        )

        def field(v):
            return v[0] if t is None else v[0] + t[:, None] * (v[1] - v[0])

        r, s = base - field(B), delta - field(D)
        rr = w @ np.sum(r * r, axis=1)
        rs = w @ np.sum(r * s, axis=1)
        ss = w @ np.sum(s * s, axis=1)
        # Penalize opaque replacement of the material under a light.
        optimum = -rs / (rr + 30)
        for a in (
            np.unique(
                np.clip(np.rint(np.array([optimum, need, need * 0.72]) * 255), 1, 255)
            )
            / 255
        ):
            rgb = np.clip(B + D / a, 0, 255)
            clip = (rgb - B) * a - D
            error = (rr + 30) * a * a + 2 * rs * a + ss + cost
            if t is None:
                error += np.sum(clip**2)
            else:
                # The projection residual is orthogonal to both basis columns.
                error += (
                    np.sum(clip[0] ** 2)
                    + 2 * mid * (clip[0] @ (clip[1] - clip[0]))
                    + (w @ (t * t)) * np.sum((clip[1] - clip[0]) ** 2)
                )
            if error < best[0]:
                suffix = f"{round(255*a):02x}"
                paint = [color(b + d / a) + suffix, []]
                if t is not None:
                    paint.append([*axis, *(color(c) + suffix for c in rgb)])
                best = error, paint

    candidate()
    if len(xy) >= 45:
        center = w @ xy
        x = xy - center
        cov = x.T @ (w[:, None] * x) + np.eye(2) * 0.01
        cross = x.T @ (w[:, None] * (delta - d))
        root = np.linalg.cholesky(cov)
        u = np.linalg.svd(np.linalg.solve(root, cross), full_matrices=False)[0][:, 0]
        axis = np.linalg.solve(root.T, u)
        axis /= np.linalg.norm(axis)
        t = x @ axis
        lo, hi = np.quantile(t, [0.035, 0.965])
        if hi - lo > 4:
            endpoints = np.r_[center + lo * axis, center + hi * axis].round(1)
            candidate(np.clip((t - lo) / (hi - lo), 0, 1), endpoints)
    return best[1]


def light_pass(m, box, base, delta, sign, penalty):
    # Most darkening is negative, most brightening positive. Leave room
    # for colour shifts going against the main direction.
    signal = np.ascontiguousarray(
        np.clip(42 + sign * delta, 0, 255).round(), dtype="u1"
    )
    labels, groups, _ = partition(m, signal, box, penalty)
    keep = np.full(len(groups), -1, dtype=int)
    paints = []
    for i, (key, xy, w) in enumerate(pixels(groups, box, m[4])):
        paint = fit_overlay(xy, base[key], delta[key], w)
        if paint:
            keep[i] = len(paints)
            paints.append(paint)
    return keep[labels], paints


def make(row, penalty=60000):
    start = time.time()
    key = str(row["id"])
    folder = dest / key
    src = source(out / key, row)
    code, colors, target = line(src, folder)
    paths = [p[:, :2] for _, p in b6.decode(alpha.convert(code, True))]
    w, h = row["dimensions"]
    w, h = round(N * w / max(w, h)), round(N * h / max(w, h))
    x, y = (N - w) // 2, (N - h) // 2
    box = (x, y, x + w, y + h)
    img = Image.open(out.parent / "extract" / key / "corrected.png").convert("RGB")
    flat = np.asarray(img.resize((N, N), Image.Resampling.LANCZOS))
    m = mesh(paths, target, box)
    fill, base = base_pass(m, flat, box)
    delta = target.astype(float) - base
    luma = delta @ [0.299, 0.587, 0.114]
    dark = np.clip(0.5 - luma / 8, 0, 1)[:, :, None]
    passes = dict(
        fill=fill,
        shadow=light_pass(m, box, base, delta * dark, -1, penalty),
        highlight=light_pass(m, box, base, delta * (1 - dark), 1, penalty),
    )
    obj = dict(
        version=1,
        size=N,
        grid=grid,
        box=box,
        stroke=dict(b6a=code, colors=colors),
        **geometry(m, passes),
    )
    raw = json.dumps(obj, separators=(",", ":"), allow_nan=False)
    (folder / f"{penalty}.js").write_text(f"loadProject({key},{raw})")
    Image.fromarray(src).save(folder / "reference.png")
    Image.fromarray(src).resize((112, 112), Image.Resampling.LANCZOS).save(
        folder / "thumb.jpg", quality=86
    )
    print(
        key,
        round(time.time() - start, 1),
        len(colors),
        *[len(obj[k]) for k in passes],
        len(raw),
        flush=True,
    )


def rows():
    return json.loads((out / "manifest.json").read_text())


def page():
    data = []
    for row in rows():
        key = str(row["id"])
        if not (dest / key / "60000.js").exists():
            continue
        meta = {k: row[k] for k in ["id", "game", "artist", "source", "dimensions"]}
        meta.update(
            fine=(dest / key / "30000.js").exists(),
            bytes=row["sizes"][row["original"]],
            face=(np.array(faces[key][0]) / 320).tolist(),
        )
        data.append(meta)
    engine = (here / "renderer.js").read_text().split("// Only the viewport")[0]
    text = (here / "light.html").read_text().replace("/*ENGINE*/", engine)
    (dest / "index.html").write_text(
        text.replace(
            "PANEL_ROWS", json.dumps(data, ensure_ascii=False).replace("<", r"\u003c")
        )
    )
    (dest / "manifest.json").write_text(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--jobs", type=int, default=8)
    parser.add_argument("--penalty", type=int, choices=[30000, 60000], default=60000)
    parser.add_argument("--page", action="store_true")
    parser.add_argument("--zip", action="store_true")
    args = parser.parse_args()
    if args.zip:
        page()
        data = json.loads((dest / "manifest.json").read_text())
        assert len(data) == 32
        with zipfile.ZipFile(
            dest.with_suffix(".zip"), "w", zipfile.ZIP_DEFLATED
        ) as archive:
            for f in ["index.html", "manifest.json", "results.csv"]:
                archive.write(dest / f, f)
            for r in data:
                key = str(r["id"])
                for file in ["60000.js", "reference.png", "thumb.jpg"] + (
                    ["30000.js"] if r["fine"] else []
                ):
                    archive.write(dest / key / file, key + "/" + file)
        with zipfile.ZipFile(
            dest.parent / "brush-light-projects.zip", "w", zipfile.ZIP_DEFLATED
        ) as archive:
            for r in data:
                key = str(r["id"])
                for level in ([30000, 60000] if r["fine"] else [60000]):
                    raw = (dest / key / f"{level}.js").read_text().split(",", 1)[1][:-1]
                    assert (
                        json.loads(raw)["stroke"]["b6a"]
                        == (dest / key / "V4.brush").read_text()
                    )
                    archive.writestr(f"{level}/{key}.brush.json", raw)
                archive.write(dest / key / "V4.brush", f"ink/{key}.brush")
        raise SystemExit
    if args.page:
        page()
        raise SystemExit
    with ProcessPoolExecutor(args.jobs) as pool:
        list(
            pool.map(
                partial(make, penalty=args.penalty),
                [r for r in rows() if not args.ids or str(r["id"]) in args.ids],
            )
        )
    page()
