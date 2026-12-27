"""Check exported data, renderings, token counts and a local width edit."""

from pathlib import Path
import csv
import numpy as np
from PIL import Image
import tiktoken

from archive import unpack_archive
from brush import decode, render, save, unpack

out = Path(__file__).parent / "results"
encoding = tiktoken.get_encoding("o200k_base")
rows = list(csv.DictReader((out / "metrics.csv").open()))
for row in rows:
    path = out / row["name"]
    base = path / row["level"]
    text = base.with_suffix(".brush").read_text()
    assert unpack_archive(base.with_suffix(".brz").read_bytes()) == text
    assert len(encoding.encode_ordinary(text)) == int(row["tokens"])
    if not row["selected"]:
        continue
    assert float(row["ssim"]) >= 0.995 and float(row["ink_dice"]) >= 0.98
    editable = (path / "edit.brush").read_text()
    png = np.asarray(Image.open(base.with_suffix(".png")))
    assert np.array_equal(png, render(decode(editable)))
    if row["pen_tokens"]:
        assert np.array_equal(png, render(decode((path / "pen.brush").read_text())))
print(f"{len(rows)} archives checked, all selected renders reproduced.")
# Demonstrate changing only the green outline. Keep other lines byte-for-byte.
folder = out / "apple"
original = (folder / "edit.brush").read_text()
lines = original.splitlines()
assert lines[1] == "#89ae00ff"
excerpt = "\n".join(lines[:3]) + "\n"
print(
    "Editable first stroke including header and color:",
    len(encoding.encode_ordinary(excerpt)),
    "tokens",
)
changed = []
for point in lines[2].split()[1:]:
    x, y, w = point.split(",")
    changed.append(f"{x},{y},{max(1, round(int(w) * 0.5))}")
lines[2] = "V " + " ".join(changed)
edited = "\n".join(lines) + "\n"
(folder / "thin.brush").write_text(edited)
orig = list(unpack(original))
altered = list(unpack(edited))
assert np.array_equal(orig[0][1][:, :2], altered[0][1][:, :2])
assert all(
    c == d and np.array_equal(p, q)
    for (c, p), (d, q) in zip(orig[1:], altered[1:], strict=True)
)
save(folder / "thin.png", render(decode(edited)))
