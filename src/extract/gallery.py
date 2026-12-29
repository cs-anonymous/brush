"""Generate an offline, synchronised comparison of the fixed panel."""

import sys
import json
import csv
from pathlib import Path
from zipfile import ZipFile
from compare import work, gallery, ids, cv2, np
from PIL import Image

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "brush-gallery"))
from clean_input import faces  # noqa: E402

lines = ["fine", "jkl", "anime", "manga", "edge"]
flats = ["meanshift", "iid", "appearance", "corrected"]
order = ids + [k for k in faces if k not in ids]
rows = []
samples = []
files = []
for key in order:
    meta = json.loads((gallery / key / "info.json").read_text())
    x, y, r, b = np.array(faces[key][0]) / 320
    w, h = Image.open(gallery / key / meta["original"]).size
    height, width = round(1024 * h / max(w, h)), round(1024 * w / max(w, h))
    top, left = (1024 - height) // 2, (1024 - width) // 2
    sample = dict(
        key=key,
        game=meta["game"],
        artist=meta["artist"],
        source=meta["source"],
        face=[(x + r) / 2, (y + b) / 2, min(5, 0.8 / max(r - x, b - y))],
        sizes={},
    )
    for name in ["original", *lines, *flats]:
        path = work / key / (name + ".png")
        a = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
        assert a.shape[:2] == (1024, 1024), path
        files.append(path)
        sample["sizes"][name] = path.stat().st_size
        a = a[top : top + height, left : left + width]
        if name in lines:
            n, _, stats, _ = cv2.connectedComponentsWithStats((a < 128).astype("uint8"))
            row = [
                round(100 * (a < 128).mean(), 3),
                round(100 * (a < 64).mean(), 3),
                int((stats[1:, 4] <= 8).sum()),
                "",
            ]
        else:
            lo = cv2.erode(a, np.ones((5, 5), "u1"))
            hi = cv2.dilate(a, np.ones((5, 5), "u1"))
            row = ["", "", "", round(100 * ((hi - lo).max(2) <= 8).mean(), 3)]
        rows.append([key, name, path.stat().st_size, *row])
    samples.append(sample)
with (work / "metrics.csv").open("w", newline="") as f:
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(
        ["id", "method", "bytes", "ink_pct", "dark_pct", "tiny_cc", "uniform_pct"]
    )
    writer.writerows(rows)
page = (
    (here / "viewer.html")
    .read_text()
    .replace("/*DATA*/", json.dumps(samples, ensure_ascii=False).replace("</", "<\\/"))
)
(work / "index.html").write_text(page)
with ZipFile(work / "comparison.zip", "w") as z:
    for p in [work / "index.html", work / "metrics.csv", *files]:
        z.write(p, p.relative_to(work))
for n in ["original", *lines, *flats]:
    a = [r for r in rows if r[1] == n]
    print(
        n,
        *(
            round(np.mean([r[i] for r in a]), 2)
            for i in ([3, 4, 5] if n in lines else [6])
        ),
    )
