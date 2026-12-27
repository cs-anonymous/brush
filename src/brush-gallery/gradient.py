"""Fit Stroke + Fill from RGB and a matching V4 line extraction."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from PIL import Image
from paint import N, cv2, np, line, source, out, color, fills_for, here

dest = out.parent / "brush-gradient"


def fit_gradient(xy, rgb):
    # Pick the axis explaining most RGB variation (rank-one regression).
    mid = xy.mean(0)
    X = xy - mid
    mean = rgb.mean(0)
    Y = rgb - mean
    cov = X.T @ X
    if np.linalg.det(cov) < 1e-5:
        return None
    root = np.linalg.cholesky(cov)
    u, _, _ = np.linalg.svd(np.linalg.solve(root, X.T @ Y), full_matrices=False)
    axis = np.linalg.solve(root.T, u[:, 0])
    axis /= np.linalg.norm(axis)
    t = X @ axis
    slope = t @ Y / (t @ t)
    lo, hi = t.min(), t.max()
    if hi - lo < 6:
        return None
    pred = np.clip(mean + t[:, None] * slope, 0, 255)
    gain = ((rgb - mean) ** 2 - (rgb - pred) ** 2).sum()
    if gain < max(6000, 24 * len(t)):
        return None
    return [
        *(mid + lo * axis).round(1),
        *(mid + hi * axis).round(1),
        color(mean + lo * slope),
        color(mean + hi * slope),
    ]


def fit(img, fills):
    # Approximate topmost ownership at the reference resolution.
    owner = np.zeros((N, N), "i")
    for i, (_, g) in enumerate(fills):
        if len(g) == 3:
            x, y, r = map(round, g)
            cv2.circle(owner, (x, y), r, i, -1)
        else:
            p = np.array(g, "i").reshape(-1, 2)
            cv2.fillPoly(owner, [p], i)
            cv2.polylines(owner, [p], True, i, 2)
    order = np.argsort(owner.ravel(), kind="stable")
    ends = np.bincount(owner.ravel(), minlength=len(fills)).cumsum()
    for i, end in enumerate(ends):
        ix = order[ends[i - 1] if i else 0 : end]
        if len(ix) < 16:
            continue
        y, x = np.divmod(ix, N)
        rgb = img[y, x].astype(float)
        old = np.frombuffer(bytes.fromhex(fills[i][0][1:]), "u1")
        # Limit bias from the boundary fringe of the raster approximation.
        use = np.max(abs(rgb - old), axis=1) < 55
        if use.sum() < max(12, len(ix) * 0.5):
            continue
        rgb = rgb[use]
        fills[i][0] = color(rgb.mean(0))
        if len(rgb) >= 80:
            grad = fit_gradient(np.column_stack((x[use], y[use])) + 0.5, rgb)
            if grad:
                fills[i].append(grad)


def convert(src, folder):
    code, colors, img = line(src, folder)
    fills, _ = fills_for(img)
    fit(img, fills)
    return dict(version=1, size=N, fill=fills, stroke=dict(b6a=code, colors=colors))


def one(d):
    folder = out / str(d["id"])
    to = dest / folder.name
    to.mkdir(exist_ok=True)
    src = source(folder, d)
    obj = convert(src, folder)
    pack = json.dumps(obj, separators=(",", ":"))
    (to / "project.js").write_text("show(" + folder.name + "," + pack + ")")
    Image.fromarray(src).save(to / "reference.png")
    Image.fromarray(src).resize((116, 116), Image.Resampling.LANCZOS).save(
        to / "thumb.jpg", quality=88
    )
    w, h = d["dimensions"]
    return dict(
        **{k: d[k] for k in ("id", "artist", "game", "source", "strokes")},
        content=[round(N * w / max(w, h)), round(N * h / max(w, h))],
        bytes=len(pack),
        fills=len(obj["fill"]),
        gradients=sum(len(f) == 3 for f in obj["fill"]),
    )


def from_png(path):
    import contextlib
    import multiprocessing
    import sys
    import tempfile
    import vector
    import lines
    import clean_input
    import clean
    import compress

    with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(sys.stderr):
        raw = Path(tmp)
        work = raw / "vector"
        (raw / "original.png").symlink_to(path.resolve(strict=True))
        lines.extract(raw)
        clean_input.prepare_folder(raw, work)
        vector.init(multiprocessing.Lock())
        vector.run(work / "line.png")
        if not (work / "paths.json").exists():
            raise RuntimeError("VMV extraction failed")
        compress.run(work / "paths.json")
        text = (work / "final.brush").read_text()
        v4 = list(clean.variants(None, text, True))[1]
        (work / "V4.brush").write_text(v4)
        (work / "line.png").rename(work / "clean.png")
        return convert(source(raw, dict(original="original.png")), work)


def render_page(rows):
    engine = (here / "renderer.js").read_text().split("// Only the viewport")[0]
    page = (
        (here / "gradient.html")
        .read_text()
        .replace("/*ENGINE*/", engine)
        .replace(
            "/*DATA*/", json.dumps(rows, ensure_ascii=False).replace("<", r"\u003c")
        )
    )
    return page


def preview(png, obj, output):
    import base64
    from io import BytesIO

    buf = BytesIO()
    Image.fromarray(source(png.parent, dict(original=png.name))).save(buf, format="PNG")
    ref = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    row = dict(
        id=1,
        game=png.stem,
        artist="本地输入",
        strokes=len(obj["stroke"]["colors"]),
        bytes=len(json.dumps(obj, separators=(",", ":"))),
        fills=len(obj["fill"]),
        gradients=sum(len(f) == 3 for f in obj["fill"]),
        project=obj,
        ref=ref,
    )
    with output.open("x") as f:
        f.write(render_page([row]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--page", action="store_true")
    parser.add_argument("--png", type=Path)
    parser.add_argument(
        "--preview", type=Path, help="write standalone HTML alongside PNG conversion"
    )
    parser.add_argument(
        "--lines", type=Path, help="matching V4.brush and clean.png directory"
    )
    args = parser.parse_args()
    if args.png:
        obj = (
            convert(source(args.png.parent, dict(original=args.png.name)), args.lines)
            if args.lines
            else from_png(args.png)
        )
        if args.preview:
            preview(args.png, obj, args.preview)
        print(json.dumps(obj, separators=(",", ":")))
        raise SystemExit
    dest.mkdir(exist_ok=True)
    manifest = dest / "manifest.json"
    report = dest / "report.json"
    if not args.page:
        data = json.loads((out / "manifest.json").read_text())
        assert len(data) == 32
        report.unlink(missing_ok=True)
        with ProcessPoolExecutor(8) as pool:
            rows = list(pool.map(one, data))
        manifest.write_text(json.dumps(rows, ensure_ascii=False, indent=2))
    rows = json.loads(manifest.read_text())
    if report.exists():
        scores = {r["id"]: r["scores"] for r in json.loads(report.read_text())}
        for r in rows:
            r["scores"] = scores[r["id"]]
    (dest / "index.html").write_text(render_page(rows))
