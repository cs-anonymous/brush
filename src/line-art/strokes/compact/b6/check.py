"""Validate per-axis bounds, W/O/G separation and the effect of the new geometry."""

from experiment import b6, b4, root, enc, np

for b in (20, 26):
    for i in range(-10 * b, 10 * b + 1):
        g = b6.delta(i, b) + "a"
        assert list(b6.anchors("0,0", g, b)[1] * 4) == [i, 1]
    for bad in ("1_", "10aa", "0aa", "a", "__", "1", "+aa", "a a"):
        try:
            b6.anchors("0,0", bad, b)
        except ValueError:
            continue
        raise AssertionError(bad)
    assert len(list(b6.decode(b6.header(b) + "32\t0,0\t\n"))) == 1
    total = 0
    for file in sorted((root / ("scores" if b == 26 else "base20")).glob("*.brush")):
        text = file.read_text()
        assert " " not in text
        prior = (root.parent / "b4/scores" / file.name).read_text().splitlines()[2:]
        frozen = []
        for row, old in zip(text.splitlines()[2:], prior, strict=True):
            w, o, g = row.split("\t")
            ow, og = old.split("\t")
            q = b6.anchors(o, g, b)
            assert np.array_equal(b6.split((b4.anchors(og) * 4).astype(int), b), q * 4)
            assert len(w.split(",")) <= min(7, len(q))
            frozen.append(ow.replace(" ", ",") + "\t" + o + "\t" + g)
        total += len(
            enc.encode_ordinary(
                b6.header(b).replace("\t32\t", "\t8\t") + "\n".join(frozen) + "\n"
            )
        )
    print(b, "estimated tokens at B5 width resolution and knots:", total)
