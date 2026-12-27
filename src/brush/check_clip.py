"""Evaluate the visible forehead layer against the Qiqi embedded preview only."""

from pathlib import Path
import cv2
import numpy as np
import tiktoken
import clip_brush as clip
import tsv
import lineart


def check(src, out):
    db, blocks = clip.project(src)
    ref = cv2.imread(str(out / "preview.png"), 0)
    assert ref.shape == (650, 250)
    enc = tiktoken.get_encoding("o200k_base")
    for layer, key in db.execute("select LayerId,VectorData from VectorObjectList"):
        data = list(clip.strokes(blocks[key]))
        code = (out / f"{layer}.brush").read_text()
        grid, scale, rows, _ = tsv.parse(code)
        assert len(data) == len(rows)
        for (pts, closed), row in zip(data, rows):
            words = row["G"].split()[1:]
            assert closed == (words[-1] == "z")
            assert [w.endswith("!") for w in words if w != "z"] == list(pts[:, 3])
        assert np.array_equal(tsv.image(code), cv2.imread(str(out / f"{layer}.png")))
        if layer != 112:
            continue
        for g in (1, 2, 4, 8):
            text = clip.encode(data, 250, 650, [0, 0], g, 0.62)
            image = tsv.image(text)[:, :, 0]
            rec = cv2.resize(image, (650, 650), interpolation=cv2.INTER_AREA)[
                :, 200:450
            ]
            a, b = 255 - ref, 255 - rec
            dice = 2 * np.minimum(a, b).sum() / (a.sum() + b.sum())
            print(g, len(enc.encode_ordinary(text)), round(float(dice), 5))
            if g == 4:
                (out / "112-fine.brush").write_text(text)
            if text == code:
                cv2.imwrite(
                    str(out / "comparison.png"),
                    np.hstack((ref, rec, 255 - cv2.absdiff(ref, rec))),
                )
    db.close()
    scaled = cv2.resize(ref, (370, 960), interpolation=cv2.INTER_CUBIC)
    mask = np.pad(
        np.where(scaled < 128, 0, 255).astype(np.uint8),
        ((0, 0), (295, 295)),
        constant_values=255,
    )
    traced = lineart.encode(mask, 0.55)
    (out / "112-traced.brush").write_text(traced)
    rec = cv2.resize(
        tsv.image(traced)[:, :, 0], (650, 650), interpolation=cv2.INTER_AREA
    )[:, 200:450]
    print(
        "traced",
        len(tsv.parse(traced)[2]),
        len(enc.encode_ordinary(traced)),
        float(
            2
            * np.minimum(255 - ref, 255 - rec).sum()
            / ((255 - ref).sum() + (255 - rec).sum())
        ),
    )


if __name__ == "__main__":
    check(Path("../七七札clip.zip"), Path("results-clip/七七札clip"))
