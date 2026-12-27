"""Build the self-contained viewer, verify every score, and bundle the data."""

from pathlib import Path
import sys
import json
import zipfile
import cv2
from ink_coverage import coverage
import numpy as np

base = Path(__file__).resolve().parent
sys.path.insert(0, str(base.parents[1] / "brush"))
import tsv  # noqa: E402

titles = {
    "yae": "原神 · 八重神子",
    "8676015": "绝区零 · 星见雅",
    "9344357": "原神 · 三格插画",
    "9775430": "鸣潮 · 椿与漂泊者",
    "12595683": "终末地 · 角色立绘",
    "12399251": "原神 · 双人近景",
    "8653296": "绝区零 · 对话漫画",
    "photo": "NASA · 宇航员",
}
for path in sorted(base.glob("*.brush")):
    if (base / (path.stem + ".json")).is_file():
        titles.setdefault(path.stem, path.stem)
files = {}
lines = [
    "id,segments,paths,variable_width,points,ink_dice,constant_width_dice,under5px,median_arc_px"
]


def dice(ink, rgb):
    x = 1 - rgb[:, :, 0].astype(float) / 255
    return 2 * np.minimum(ink, x).sum() / (ink + x).sum()


for k, title in titles.items():
    score = base / f"{k}.brush"
    if not score.exists():
        continue
    s = score.read_text()
    files[k] = [title, s]
    g, q, rows, _ = tsv.parse(s)
    raw = json.loads((base / f"{k}.json").read_text())
    assert len(rows) == len(raw["paths"])
    lengths = [np.linalg.norm(np.diff(p, axis=0), axis=1).sum() for p in raw["paths"]]
    points = variable = 0
    for row, source in zip(rows, raw["paths"]):
        a = tsv.anchors(row, g)
        b = np.rint(np.asarray(source) * 960 / 1024 * g) / g
        b = b[np.r_[True, np.any(np.diff(b, axis=0) != 0, axis=1)]]
        assert np.array_equal(a, b)
        w = np.array(row["W"].split(), int)
        assert len(a) == len(w) and min(w) > 0
        variable += int(w.max() != w.min())
        points += len(w)
    y = tsv.image(s)
    assert np.array_equal(y, cv2.imread(str(base / f"{k}-render.png")))
    inp = coverage(base / f"{k}-input.png")
    ink = cv2.resize(inp, (960, 960), interpolation=cv2.INTER_AREA)
    constant = tsv.image(
        "\n".join(s.splitlines()[:2] + ["16\t" + r["G"] for r in rows])
    )
    lines.append(
        f"{k},{raw['segments']},{len(rows)},{variable},{points},{dice(ink, y):.4f},{dice(ink, constant):.4f},{sum(v < 5 for v in lengths)},{np.median(lengths):.1f}"
    )
print("\n".join(lines))
(base / "metrics.csv").write_text("\n".join(lines) + "\n")
template = (base / "viewer.template").read_text()
(base / "index.html").write_text(
    template.replace(
        "__FILES__", json.dumps(files, ensure_ascii=False).replace("<", r"<")
    )
)
with zipfile.ZipFile(base / "strokes.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for name in [
        "index.html",
        "metrics.csv",
        "README.md",
        "predict.py",
        "export.py",
        "ink_coverage.py",
        "package.py",
        "run.sh",
        "viewer.template",
    ]:
        if (base / name).exists():
            z.write(base / name, "line-art/strokes/" + name)
    for name in ["brush.py", "tsv.py"]:
        z.write(base.parents[1] / "brush" / name, "brush/" + name)
    for k in files:
        for suffix in [".brush", ".json", "-render.png", "-input.png"]:
            z.write(base / (k + suffix), "line-art/strokes/" + k + suffix)
