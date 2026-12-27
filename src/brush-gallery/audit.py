"""Measure overlapping diagnostic groups on frozen B6A strokes, without edits."""

from concurrent.futures import ProcessPoolExecutor
from compress import alpha, out, np, b6


def measure(f):
    text = f.read_text()
    rows = text.splitlines(keepends=True)[2:]
    stats = np.zeros((8, 2), dtype=int)
    for line, (_, p) in zip(rows, b6.decode(alpha.convert(text, True)), strict=True):
        ds = np.linalg.norm(np.diff(p[:, :2], axis=0), axis=1)
        length = ds.sum()
        width = ((p[:-1, 2] + p[1:, 2]) @ ds / (2 * length)) if length else p[0, 2]
        short = length < 5
        thin = width < 0.5
        for i, hit in enumerate(
            (
                True,
                len(p) == 1,
                length < 3,
                short,
                length < 10,
                thin,
                short and thin,
                short or thin,
            )
        ):
            if hit:
                stats[i, 0] += 1
                stats[i, 1] += len(line)
    return stats


if __name__ == "__main__":
    with ProcessPoolExecutor(8) as pool:
        total = sum(pool.map(measure, sorted(out.glob("*/final.brush"))))
    for name, row in zip(
        ("all", "dot", "<3", "<5", "<10", "thin", "both", "either"), total
    ):
        print(name, *row, (row * 100 / total[0]).round(2))
