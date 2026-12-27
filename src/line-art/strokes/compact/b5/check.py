"""Check carry limits, geometry, width preservation and encoding cost."""

import numpy as np
from experiment import root, b4, b5, tokens

for i in range(-78, 79):
    assert b5.read(b5.delta(i)) == i
for g in ("0,0+++a_", "0,0++zA", "0,0a", "0,0__", "0,0+_a", "0,0 aa", "0,0++z++z"):
    try:
        b5.anchors(g)
    except ValueError:
        continue
    raise AssertionError(g)
assert b5.geometry(np.array([[0, 0], [78, 0]])) == "0,0++z_"
assert len(b5.split(np.array([[0, 0], [79, 0]]))) == 3


def unlimited(x):
    if not x:
        return "_"
    q, r = divmod(abs(int(x)) - 1, 26)
    return "+" * q + chr((97 if x > 0 else 65) + r)


costs = np.zeros(3, dtype=int)
for file in sorted((root / "scores").glob("*.brush")):
    prev = (root.parent / "b4/scores" / file.name).read_text().splitlines()[2:]
    new = file.read_text().splitlines()[2:]
    variants = [[], [], []]
    for old, row in zip(prev, new, strict=True):
        w, g = old.split("\t")
        width, code = row.split("\t")
        assert width == w.replace(" ", ",")
        xy = (b4.anchors(g) * 4).astype(int)
        points = (b5.anchors(code) * 4).astype(int)
        assert np.array_equal(points, b5.split(xy))
        assert np.array_equal(xy[[0, -1]], points[[0, -1]])
        first = g.split()[0]
        unlimited_code = first + "".join(unlimited(d) for d in np.diff(xy, axis=0).flat)
        for out, s in zip(variants, (g.replace(" ", ""), unlimited_code, code)):
            out.append(width + "\t" + s)
    costs += [tokens(b5.HEADER + "\n".join(lines) + "\n") for lines in variants]
print("No spaces, fixed W syntax. Dot / unlimited plus / bounded plus:", costs)
