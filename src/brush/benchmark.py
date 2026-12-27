"""Process only the pinned Wacom sample set. See README for reproduction."""

import argparse
import csv
import gzip
from pathlib import Path

import cv2
import numpy as np
from skimage.metrics import structural_similarity
import tiktoken
from uim.codec.parser.will import WILL2Parser
from uim.codec.parser.uim import UIMParser

from archive import pack, unpack_archive
from dynamics import add_dynamics
from brush import readable, SIDE, LEVELS, unpack, encode, decode, render, save

tokenizer = tiktoken.get_encoding("o200k_base")


def tokens(text):
    return len(tokenizer.encode_ordinary(text))


def expand(p, start, end):
    # Wacom uniform Catmull–Rom; first and last control points are handles.
    count = len(p) - 3
    lo, hi = start, count - 1 + end
    assert hi >= lo - 1e-7
    u = np.linspace(lo, hi, 1 + max(1, int(np.ceil((hi - lo) * 6))))
    i = np.minimum(u.astype(int), count - 1)
    t = (u - i)[:, None]
    a, b, c, d = (p[i + k] for k in range(4))
    return b + 0.5 * t * (
        c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a))
    )


def load(file):
    model = (WILL2Parser() if file.suffix == ".will" else UIMParser()).parse(file)
    paths, raw = [], []
    previous = None
    for s in model.strokes:
        assert s.style.brush_uri.endswith("/Circle")
        prop = s.style.path_point_properties
        rgba = bytes(
            round(255 * getattr(prop, k)) for k in ["red", "green", "blue", "alpha"]
        ).hex()
        p = np.column_stack(
            (s.splines_x, s.splines_y, s.sizes or [prop.size] * len(s.splines_x))
        )
        assert p[:, 2].min() > 0
        v = expand(p, s.start_parameter, s.end_parameter)
        paths.append((rgba, v))
        if rgba != previous:
            raw.append("#" + rgba)
            previous = rgba

        def num(x):
            return f"{x:.4f}".rstrip("0").rstrip(".")

        raw.append(
            " ".join(
                [
                    num(s.start_parameter),
                    num(s.end_parameter),
                    *(",".join(map(num, pt)) for pt in p),
                ]
            )
        )
    # Keep the same framing for the source render and every decoder output.
    all_pts = np.vstack([p for _, p in paths])
    xy, r = all_pts[:, :2], all_pts[:, 2:]
    low, high = (xy - r * 0.5).min(axis=0), (xy + r * 0.5).max(axis=0)
    scale = (SIDE - 48) / (high - low).max()
    for _, p in paths:
        p[:, :2] -= (low + high) * 0.5
        p *= scale
        p[:, :2] += SIDE / 2
    return model, paths, "\n".join(raw) + "\n"


def metrics(ref, rec):
    def gray(x):
        return cv2.cvtColor(x, cv2.COLOR_RGB2GRAY)

    ssim = structural_similarity(gray(ref), gray(rec), data_range=255)
    a, b = 255 - ref, 255 - rec
    # Compare RGB ink coverage, treating background white as zero.
    dice = 2.0 * np.minimum(a, b).sum() / (a.sum() + b.sum())
    return dict(ssim=round(float(ssim), 6), ink_dice=round(float(dice), 6))


def run(file, folder):
    model, paths, raw = load(file)
    folder.mkdir(exist_ok=True, parents=True)
    reference = render(paths)
    save(folder / "source.png", reference)
    info = dict(
        name=folder.name,
        source=file.name,
        source_bytes=file.stat().st_size,
        strokes=len(paths),
        source_points=sum(len(s.splines_x) for s in model.strokes),
        raw_tokens=tokens(raw),
    )
    print(folder.name, info["source_bytes"], info["raw_tokens"], flush=True)
    choices = []
    for level in LEVELS:
        text = encode(paths, level)
        out = folder / (level + ".brush")
        out.write_text(text)
        text = out.read_text()
        points = list(unpack(text))
        assert [c for c, p in points] == [c for c, p in paths]
        rec = render(decode(text))
        save(folder / (level + ".png"), rec)
        data = text.encode()
        archive = pack(text)
        assert unpack_archive(archive) == text
        (folder / (level + ".brz")).write_bytes(archive)
        row = dict(
            **info,
            brz_bytes=len(archive),
            level=level,
            knots=sum(len(p) for c, p in points),
            brush_bytes=len(data),
            gzip_bytes=len(gzip.compress(data, mtime=0)),
            tokens=tokens(text),
            **metrics(reference, rec),
        )
        print(level, *list(row.values())[-6:], flush=True)
        choices.append((row, text))
        if (
            level in ("fine", "detail")
            and row["ink_dice"] >= 0.98
            and row["ssim"] >= 0.995
        ):
            break

    def meets(r):
        return r["ink_dice"] >= 0.98 and r["ssim"] >= 0.995

    row, text = min(
        choices,
        key=lambda pair: (
            not meets(pair[0]),
            pair[0]["tokens"] if meets(pair[0]) else -pair[0]["ink_dice"],
        ),
    )
    row["selected"] = 1
    editable = readable(text)
    assert all(
        c == d and np.array_equal(p, q)
        for (c, p), (d, q) in zip(unpack(text), unpack(editable), strict=True)
    )
    (folder / "edit.brush").write_text(editable)
    row["edit_tokens"] = tokens(editable)
    (folder / "selected.brush.gz").write_bytes(gzip.compress(text.encode(), mtime=0))
    if file.suffix == ".uim":
        full, count, error = add_dynamics(model, text)
        (folder / "pen.brush").write_text(full)
        assert (
            list(line for line in full.splitlines() if not line.startswith("D "))
            == text.splitlines()
        )
        row.update(
            pen_samples=count,
            pen_bytes=len(full.encode()),
            pen_gzip=len(gzip.compress(full.encode(), mtime=0)),
            pen_tokens=tokens(full),
            pressure_mae=error[:, 3].mean(),
            pressure_max=error[:, 3].max(),
            time_max_ms=1000 * error[:, 0].max(),
            xy_max_um=1e6 * error[:, 1:3].max(),
            angle_max_rad=error[:, 4:].max(),
        )
    for r, _ in choices:
        yield r


def sources(root):
    for f in sorted((root / "will").glob("*.will")):
        yield f, f.stem
    yield root / "special/ink.uim", "ink"
    yield next((root / "uim_3.1.0").glob("5)*.uim")), "cell"


def write_csv(path, rows):
    with path.open("w", newline="") as out:
        w = csv.DictWriter(
            out, fieldnames=list(dict.fromkeys(k for row in rows for k in row))
        )
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("ink", type=Path)
    cli.add_argument("--out", type=Path, default=Path("results"))
    args = cli.parse_args()
    rows = [row for f, name in sources(args.ink) for row in run(f, args.out / name)]
    write_csv(args.out / "metrics.csv", rows)
