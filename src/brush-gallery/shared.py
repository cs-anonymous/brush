"""Fit editable, signed-edge fills to the fixed RGB/V4 gallery."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from PIL import Image
import csv
import zipfile
import shutil
import subprocess
import time
from planar import mesh, partition, contours, solve as solve, simplify as simplify, grid, lib
from paint import N, cv2 as cv2, np, line, source, out, color, here, b6, alpha


dest = out.parent / "brush-shared"
baseline = out.parent / "brush-gradient"


def prepare(folder, d, lines):
    src = source(folder, d)
    code, colors, img = line(src, lines)
    paths = [p[:, :2] for _, p in b6.decode(alpha.convert(code, True))]
    w, h = d["dimensions"]
    w, h = round(N * w / max(w, h)), round(N * h / max(w, h))
    x, y = (N - w) // 2, (N - h) // 2
    box = (x, y, x + w, y + h)
    return code, colors, img, box, mesh(paths, img, box)


levels = (18000, 30000, 60000)


def paint_fit(xy, rgb, confidence):
    # Downweight contaminated edge samples, especially on large flat fields.
    w = 0.5 + confidence
    mean = w @ rgb / w.sum()
    w *= 1 / np.sqrt(1 + np.mean((rgb - mean) ** 2, axis=1) / 225)
    mean = w @ rgb / w.sum()
    solid = color(mean)
    if len(rgb) < 50:
        return solid, None
    mid = w @ xy / w.sum()
    X = xy - mid
    cov = X.T @ (w[:, None] * X)
    if np.linalg.det(cov) < 1e-5:
        return solid, None
    root = np.linalg.cholesky(cov)
    u, _, _ = np.linalg.svd(
        np.linalg.solve(root, X.T @ (w[:, None] * (rgb - mean))), full_matrices=False
    )
    axis = np.linalg.solve(root.T, u[:, 0])
    axis /= np.linalg.norm(axis)
    t = X @ axis
    if np.ptp(t) < 6:
        return solid, None

    # Select finite ramp endpoints, including constant tails. Compare
    # clipped colours as the browser will actually display them.
    def loss(delta):
        return (w @ (delta**2 + 12 * abs(delta))).sum()

    threshold = loss(rgb - mean) - max(6000, 24 * w.sum())
    winner = None
    limits = np.quantile(t, [0, 0.04, 0.16, 0.5, 0.84, 0.96, 1])
    for i, j in [(0, 6), (1, 5), (2, 4), (1, 3), (3, 5)]:
        a, b = limits[i], limits[j]
        if b - a < 4:
            continue
        z = np.clip((t - a) / (b - a), 0, 1)
        c = w @ z / w.sum()
        slope = ((z - c) * w) @ rgb / max(w @ (z - c) ** 2, 1e-8)
        lo, hi = np.clip(np.array([mean - c * slope, mean + (1 - c) * slope]), 0, 255)
        err = loss(rgb - lo - z[:, None] * (hi - lo))
        if err < threshold:
            threshold = err
            winner = [
                *(mid + a * axis).round(1),
                *(mid + b * axis).round(1),
                color(lo),
                color(hi),
            ]
    return solid, winner


def fit(m, img, box, penalty):
    labels, groups, initial = partition(m, img, box, penalty)
    x, y, u, _ = box
    count = len(groups)
    verts, edges, rings, stats = contours(m, labels, count)
    fills = []
    for ring, ix in zip(rings, groups):
        yy, xx = np.divmod(ix, u - x)
        xx += x
        yy += y
        rgb = img[yy, xx].astype(float)
        solid, axis = paint_fit(
            np.column_stack([xx, yy]) + 0.5, rgb, m[4][yy, xx].astype(float)
        )
        record = [solid, ring]
        if axis:
            record.append(axis)
        fills.append(record)
    stats.update(
        fills=count,
        small=sum(len(group) < 16 for group in groups),
        gradients=sum(len(f) == 3 for f in fills),
        initial=initial,
    )
    return dict(nodes=verts, edges=edges, fill=fills), stats


def project(prepared, p):
    code, colors, img, box, m = prepared
    geo, stats = fit(m, img, box, p)
    obj = dict(
        version=1, size=N, grid=grid, stroke=dict(b6a=code, colors=colors), **geo
    )
    return json.dumps(obj, separators=(",", ":"), allow_nan=False), stats


def run(d):
    started = time.time()
    name = str(d["id"])
    prepared = prepare(out / name, d, out / name)
    folder = dest / name
    folder.mkdir(exist_ok=True)
    for item in ["reference.png", "thumb.jpg", "project.js"]:
        shutil.copyfile(baseline / name / item, folder / item)
    results = []
    for p in levels:
        pack, stats = project(prepared, p)
        (folder / f"{p}.js").write_text(f"loadFit({name},{p},{pack})")
        results.append(dict(penalty=p, bytes=len(pack), **stats))
    print(name, round(time.time() - started, 2), flush=True)
    return results


def page():
    rows = json.loads((dest / "manifest.json").read_text())
    if (dest / "report.json").exists():
        rows = json.loads((dest / "report.json").read_text())
    engine = (here / "renderer.js").read_text().split("// Only the viewport")[0]
    (dest / "index.html").write_text(
        (here / "shared.html")
        .read_text()
        .replace("/*ENGINE*/", engine)
        .replace(
            "/*DATA*/", json.dumps(rows, ensure_ascii=False).replace("<", r"\u003c")
        )
    )


def export_report():
    rows = json.loads((dest / "report.json").read_text())
    with (dest / "results.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(
            [
                "id",
                "game",
                "penalty",
                "fills",
                "bytes",
                "gradients",
                "psnr",
                "mae",
                "large_error_fraction",
                "shared_edges",
                "stroke_length_fraction",
                "small_fills",
            ]
        )
        for row in rows:
            for r in [row, *row["options"]]:
                score = r["score"]
                writer.writerow(
                    [
                        row["id"],
                        row["game"],
                        r.get("penalty", "baseline"),
                        r["fills"],
                        r["bytes"],
                        r["gradients"],
                        score["psnr"],
                        score["mae"],
                        score["large"],
                        r.get("shared", ""),
                        r["reused"] / r["boundary"] if r.get("boundary") else "",
                        r.get("small", ""),
                    ]
                )
    with zipfile.ZipFile(dest.with_suffix(".zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for file in ["index.html", "manifest.json", "report.json", "results.csv"]:
            z.write(dest / file, file)
        for row in rows:
            for name in [
                "project.js",
                "reference.png",
                "thumb.jpg",
                *[f"{p}.js" for p in levels],
            ]:
                file = Path(str(row["id"])) / name
                z.write(dest / file, file)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--page", action="store_true")
    parser.add_argument("--jobs", type=int, default=10)
    parser.add_argument("--png", type=Path, help="original with a matching V4 cache")
    parser.add_argument(
        "--lines", type=Path, help="directory containing clean.png and V4.brush"
    )
    parser.add_argument("--penalty", type=int, choices=levels, default=30000)
    parser.add_argument("--zip", action="store_true")
    args = parser.parse_args()
    if bool(args.png) != bool(args.lines):
        parser.error("--png and --lines must be supplied together")
    if not args.page and not args.zip:
        dest.mkdir(exist_ok=True)
        lib.parent.mkdir(exist_ok=True)
        subprocess.run(
            [
                "g++",
                "-std=c++17",
                "-Wall",
                "-O3",
                "-fPIC",
                "-shared",
                here / "region_fit.cpp",
                "-o",
                lib,
            ],
            check=True,
        )
        if args.png:
            with Image.open(args.png) as image:
                d = dict(original=args.png.name, dimensions=image.size)
            print(project(prepare(args.png.parent, d, args.lines), args.penalty)[0])
            raise SystemExit
        (dest / "report.json").unlink(missing_ok=True)
        rows = json.loads((baseline / "manifest.json").read_text())
        data = json.loads((out / "manifest.json").read_text())
        assert len(rows) == len(data) == 32
        with ProcessPoolExecutor(args.jobs) as pool:
            for d, r, options in zip(data, rows, pool.map(run, data)):
                assert d["id"] == r["id"]
                r["options"] = options
        (dest / "manifest.json").write_text(
            json.dumps(rows, indent=2, ensure_ascii=False)
        )
    if (here / "shared.html").exists():
        page()
    if args.zip:
        export_report()
