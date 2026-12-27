"""Publish the low-token variants. Each preview must be decoded from its TSV."""

from pathlib import Path
import csv
import json

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from report_tsv import OUT, NAMES, outline, picture
from light import preview
from benchmark import metrics, tokens
import tsv


def check(r):
    tier, name = r["tier"], r["name"]
    folder = OUT / name
    data = (folder / (tier + ".tsv")).read_text()
    g, q, rows, defs = tsv.parse(data)
    art = r["kind"] == "art"
    ref = cv2.imread(str(folder / "source.png"))[:, :, ::-1].copy()
    rec = tsv.image(data)
    assert np.array_equal(rec, cv2.imread(str(folder / (tier + ".png")))[:, :, ::-1])
    assert len(rows) == int(r["paths"]) and tokens(data) == int(r["tokens"])
    for k, v in metrics(ref, rec).items():
        assert float(r[k]) == v
    assert preview(ref, rec) == float(r["preview"])
    if tier in ("90", "95"):
        assert float(r["ink_dice"]) >= int(tier) / 100
    singles = [] if art else [tsv.score(g, q, [row]) for row in rows]
    return dict(
        **r,
        data=data,
        xy=[outline(row, g, q, art) for row in rows],
        rec=picture(folder / (tier + ".png")),
        pen_lines=singles,
        pen_cost=[tokens(s) for s in singles],
        line_cost=[
            tokens(line + "\n")
            for line in data.splitlines()
            if not line.startswith(("!", "*"))
        ],
    )


def sheet(all_rows):
    names = ["hero", "group", "moscow", "ship"]
    size = 390
    pic = Image.new("RGB", (1640, 1920), "#f4f4ee")
    d = ImageDraw.Draw(pic)
    font = ImageFont.truetype("DejaVuSans.ttf", 20)
    bold = ImageFont.truetype("DejaVuSans-Bold.ttf", 25)
    d.text(
        (20, 16), "BRUSH   /   B2     +     LOW TOKEN STUDY", fill="#154638", font=bold
    )
    for j, (key, caption) in enumerate(
        [
            ("source", "Source"),
            ("95", "Dice ≥ 95%"),
            ("90", "Dice ≥ 90%"),
            ("small", "Thumbnail selection"),
        ]
    ):
        x = 16 + 406 * j
        d.text((x, 64), caption, font=bold, fill="#154638")
        for i, n in enumerate(names):
            y = 112 + 442 * i
            im = Image.open(OUT / n / (key + ".png"))
            if n == "hero":
                im = im.crop((250, 10, 710, 470))
            pic.paste(im.resize((size, size), Image.Resampling.LANCZOS), (x, y))
            if j:
                a = all_rows[n][key]
                label = (
                    f"{int(a['tokens']):,} tokens  /  {float(a['ink_dice']):.1%} Dice"
                )
            else:
                label = [
                    "Wikipe-tan  ·  face detail",
                    "Canterbury",
                    "Moscow",
                    "Sailboat",
                ][i]
            d.text((x + 5, y + 398), label, fill="#154638", font=font)
    d.text(
        (18, 1881),
        "Wikipe-tan: Kasuga & Editor at Large, adapted under CC BY-SA 3.0     /     Canterbury: DemonDays64, CC0     /     Wacom: Apache 2.0",
        font=font,
        fill="#45605a",
    )
    pic.save(OUT / "light.png")


if __name__ == "__main__":
    selected = {r["name"]: r for r in csv.DictReader((OUT / "selected.csv").open())}
    items = {name: {} for name in NAMES}
    scores = list(csv.DictReader((OUT / "light.csv").open()))
    for r in scores:
        items[r["name"]][r["tier"]] = check(r)
    groups = []
    for k, a in items.items():
        assert set(a) >= {"90", "95", "small"}
        groups.append(
            dict(
                title=NAMES[k],
                ref=picture(OUT / k / "source.png"),
                prior=selected[k]["tokens"],
                tiers=a,
            )
        )
    sheet(items)
    template = Path("tsv.template.html").read_text()
    (OUT / "compact.html").write_text(
        template.replace(
            "/*SCORES*/", json.dumps(groups, ensure_ascii=False, separators=(",", ":"))
        )
    )
    print("Verified", len(scores), "compact scores")
