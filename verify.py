"""Check the eight frozen B6A files, full renders and metrics. No file writes."""

import csv
import hashlib
from pathlib import Path
import sys
import json

here = Path(__file__).resolve().parent
folder = here / "src/line-art/strokes/compact/b6/pressure"
sys.path.insert(0, str(folder))
from alpha import convert  # noqa: E402

checks = json.loads((here / "manifest.json").read_text())
if sys.argv[1:] != ["--full"]:
    if sys.argv[1:]:
        sys.exit("Usage: python verify.py [--full]")
    for name, digest in checks.items():
        raw = (folder / "gentle/alpha" / (name + ".brush")).read_bytes()
        text = raw.decode()
        if hashlib.sha256(raw).hexdigest() != digest or convert(convert(text, True)) != text:
            sys.exit(f"Verification failed: {name}")
    print(f"Verified {len(checks)} B6A files (SHA-256 and codec round trip).")
    sys.exit(0)

from compare import count, target, tsv, cv2, np  # noqa: E402
import b6  # noqa: E402

with (folder / "gentle/results.csv").open() as f:
    rows = {
        r["id"]: r
        for r in csv.DictReader(f)
        if r["fit"] == "fit" and r["quantization"] == "both"
    }
assert checks.keys() == rows.keys() and len(checks) == 8
total = np.zeros(7)
for k, digest in checks.items():
    path = folder / "gentle/alpha" / (k + ".brush")
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == digest, k
    text = raw.decode()
    expanded = convert(text, True)
    assert convert(expanded) == text
    assert expanded == (folder / "gentle/even" / path.name).read_text()
    initial = (folder.parent / "scores" / path.name).read_text().splitlines()[2:]
    ws = pts = nodes = 0
    for r, old, wrow in zip(
        text.splitlines()[2:], initial, expanded.splitlines()[2:], strict=True
    ):
        w, o, g = r.split("\t")
        assert [o, g] == old.split("\t")[1:]
        ws += count(w)
        pts += len(b6.anchors(o, g, 26))
        nodes += len(wrow.split("\t")[0].split(","))
    img = tsv.image(expanded)[:, :, 0]
    assert np.array_equal(
        img, cv2.imread(str(folder / "gentle/even" / (k + ".png")), 0)
    )
    y = 1 - img.astype(float) / 255
    ink = target(k)
    dice = 2 * np.minimum(ink, y).sum() / (ink.sum() + y.sum())
    assert abs(dice - float(rows[k]["dice"])) < 1e-10
    assert [ws, count(text), nodes] == [
        int(rows[k][x]) for x in ("letters", "total_default", "nodes")
    ]
    values = [len(initial), pts, nodes, len(raw), ws, count(text), dice]
    print(k, *values)
    total += values
print("strokes, points, knots, bytes, W tokens, tokens, mean Dice")
print(*map(int, total[:-1]), total[-1] / len(checks))
