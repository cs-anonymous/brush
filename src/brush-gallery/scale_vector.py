"""Run VMV on a fixed 1024 grid and on a 2x face crop."""

from pathlib import Path
import multiprocessing as mp
import json
import sys
import shutil
from PIL import Image
import vector
from clean_vector import process

root = Path(__file__).resolve().parents[2] / "build"
names = "512 1024 1536 2048 interp sr median".split()


def roi(r):
    if r["id"] == 8755417:
        return [240, 120, 752, 632]
    x, y, u, v = r["face"]
    a, b = [max(0, min(512, round(c * 512) - 256)) for c in (x + u, y + v)]
    return [a, b, a + 512, b + 512]


def prepare(r):
    d = root / "scales" / str(r["id"])
    (d / "box.json").write_text(json.dumps(roi(r)))
    for k in names:
        for mode in ("crop", "full"):
            f = d / mode / k
            f.mkdir(parents=True, exist_ok=True)
            if k == "1024" and mode == "full":
                for n in ("line.png", "paths.json", "metrics.json", "final.brush"):
                    shutil.copyfile(root / "brush-light" / d.name / n, f / n)
                continue
            img = Image.open(d / (k + ".png"))
            if mode == "crop":
                img = img.crop(tuple(round(i * img.width / 1024) for i in roi(r)))
            img.resize((1024, 1024), Image.Resampling.LANCZOS).save(f / "line.png")
            if not (f / "metrics.json").exists():
                yield f / "line.png"


if __name__ == "__main__":
    rows = json.loads((root / "brush-refined/manifest.json").read_text())
    jobs = [
        f
        for key in sys.argv[1:] or ["8755417"]
        for f in prepare(next(r for r in rows if str(r["id"]) == key))
    ]
    ctx = mp.get_context("fork")
    with ctx.Pool(18, vector.init, (ctx.Lock(),)) as pool:
        list(pool.imap_unordered(process, jobs))
