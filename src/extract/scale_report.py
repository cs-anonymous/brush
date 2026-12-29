"""Unpad scales to native pixel coordinates; compare ink and inspect live paths."""

import csv
import json
import sys
from itertools import combinations
from pathlib import Path
from PIL import Image
import numpy as np
from concurrent.futures import ProcessPoolExecutor

here = Path(__file__).resolve().parents[2]
root = here / "build/scales"
gallery = here / "build/brush-gallery"
rows = json.loads((here / "build/brush-refined/manifest.json").read_text())
names = "512 1024 1536 2048 interp sr median".split()


def normalize(r):
    key = str(r["id"])
    d = root / key
    w, h = Image.open(next((gallery / key).glob("original.*"))).size
    inks = {}
    for k in names:
        img = Image.open(d / (k + ".png"))
        n = img.width
        if k in ("interp", "sr"):
            n = 1024
        a, b = (round(i * n / max(w, h)) for i in [w, h])
        x, y = round((n - a) / 2), round((n - b) / 2)
        aligned = img.crop(
            tuple(i * (img.width // n) for i in (x, y, x + a, y + b))
        ).resize((w, h), Image.Resampling.LANCZOS)
        (d / "native").mkdir(exist_ok=True)
        aligned.save(d / "native" / (k + ".png"))
        inks[k] = 255 - np.asarray(aligned)
    return [
        [
            key,
            w,
            h,
            a,
            b,
            float(inks[a].mean() / 255),
            float(inks[b].mean() / 255),
            float(
                2 * np.minimum(inks[a], inks[b]).sum() / (inks[a].sum() + inks[b].sum())
            ),
        ]
        for a, b in combinations(names, 2)
    ]


def page():
    for r in rows:
        d = root / str(r["id"])
        r["original"] = (
            "../brush-gallery/"
            + d.name
            + "/"
            + next((gallery / d.name).glob("original.*")).name
        )
        r.pop("events", None)
        r["code"] = {}
        if (d / "crop").exists():
            r["box"] = json.loads((d / "box.json").read_text())
            r["paths"] = {
                k: json.loads((d / "crop" / k / "paths.json").read_text())["paths"]
                for k in names
            }
            for mode in ("full", "crop"):
                for k in names:
                    f = d / mode / k / "final.brush"
                    if f.exists():
                        r["code"][mode + "/" + k] = f.read_text()
    engine = (
        (here / "src/brush-gallery/renderer.js")
        .read_text()
        .split("// Only the viewport")[0]
    )
    html = (
        Path(__file__)
        .with_name("scales.html")
        .read_text()
        .replace("/*ENGINE*/", engine)
        .replace("ROWS_JSON", json.dumps(rows, ensure_ascii=False))
    )
    (root / "index.html").write_text(html)


if __name__ == "__main__":
    if "--page" in sys.argv:
        page()
    else:
        with (
            ProcessPoolExecutor(5) as pool,
            (here / "metrics/scale-pairs.csv").open("w") as f,
        ):
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(
                ["id", "width", "height", "a", "b", "ink_a", "ink_b", "overlap"]
            )
            for comparisons in pool.map(normalize, rows):
                writer.writerows(comparisons)
