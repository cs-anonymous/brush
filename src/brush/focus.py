"""Single illustration pilot with an explicit, manually chosen face region."""

from pathlib import Path
import cv2
from PIL import Image, ImageDraw, ImageFont
from light import (
    read_art,
    flatten,
    poly,
    short_art,
    image,
    preview,
    metrics,
    tokens,
    save,
    OUT,
)
from benchmark import write_csv


def experiment():
    paths, defs, ref, _ = read_art(Path("samples/art/hero.svg"))
    flat = flatten(paths)
    folder = OUT / "hero"
    rows = []
    for tol in [3, 4, 5, 6, 7, 9, 12]:
        for drop in [25, 40, 55, 70, 95, 120, 140]:
            geo = []
            for item in flat:
                x, y = item[3].mean(axis=0)
                protect = 370 < x < 580 and 132 < y < 302
                group = poly([item], 0.75 if protect else tol, 0 if protect else drop)
                if group:
                    style, w, _, p, s = group[0]
                    geo.append((style, w, bool(geo) and item[2], p, s))
            text, n = short_art(geo, defs, 1, tol)
            rec = image(text)
            crop = (slice(130, 300), slice(370, 580))
            row = dict(
                tol=tol,
                drop=drop,
                tokens=tokens(text),
                points=n,
                paths=len(geo),
                preview=preview(ref, rec),
                face_dice=metrics(ref[crop], rec[crop])["ink_dice"],
                **metrics(ref, rec),
            )
            rows.append((row, text))
    write_csv(OUT / "focus.csv", [r for r, _ in rows])
    for k in [4000, 5000, 6000, 7000, 7700]:
        options = [a for a in rows if a[0]["tokens"] <= k]
        if not options:
            continue
        r, text = max(options, key=lambda x: x[0]["preview"])
        print(k, r)
        (folder / f"face{k}.tsv").write_text(text)
        save(folder / f"face{k}.png", image(text))


def sheet():
    folder = OUT / "hero"
    out = Image.new("RGB", (1400, 605), "#f3f4ee")
    d = ImageDraw.Draw(out)
    title = ImageFont.truetype("DejaVuSans-Bold.ttf", 22)
    label = ImageFont.truetype("DejaVuSans.ttf", 19)
    ref = cv2.imread(str(folder / "source.png"))[:, :, ::-1]
    for j, (file, name) in enumerate(
        [
            ("source", "Source"),
            ("lost-details", "Size filter"),
            ("face6000", "Face priority"),
            ("95", "95% tier"),
        ]
    ):
        im = Image.open(folder / (file + ".png"))
        x = 11 + j * 348
        out.paste(im.crop((315, 40, 650, 470)), (x, 58))
        d.text((x, 15), name, fill="#154638", font=title)
        if j:
            text = (folder / (file + ".tsv")).read_text()
            rec = image(text)
            m = metrics(ref, rec)
            d.text(
                (x, 500),
                f"{tokens(text):,} tokens    {m['ink_dice']:.1%} Dice",
                fill="#154638",
                font=label,
            )
    d.text(
        (10, 564),
        "Wikipe-tan  /  Kasuga & Editor at Large  /  cropped and adapted under CC BY-SA 3.0",
        fill="#154638",
        font=label,
    )
    out.save(OUT / "face.png")


if __name__ == "__main__":
    experiment()
    sheet()
