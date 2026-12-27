"""Build a file:// compatible gallery and a small visual summary."""

import csv
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

root = Path(__file__).parent
out = root / "results"
rows = list(csv.DictReader((out / "metrics.csv").open()))
chosen = {r["name"]: r for r in rows if r["selected"]}
assert len(chosen) == 20
for name, r in chosen.items():
    r["example"] = (out / name / "edit.brush").read_text()
page = (root / "gallery.template.html").read_text()
(out / "index.html").write_text(
    page.replace("/*ROWS*/", json.dumps(rows, ensure_ascii=False))
)
image = Image.new("RGB", (1320, 3 * 390 + 100), "#f3f2ec")
draw = ImageDraw.Draw(image)
font = ImageFont.truetype("DejaVuSans.ttf", 22)
bold = ImageFont.truetype("DejaVuSans-Bold.ttf", 26)
for i, label in enumerate(
    ["Wacom source", "Brush reconstruction", "Absolute error × 6"]
):
    draw.text((28 + i * 436, 22), label, font=bold, fill="#163c36")
for j, name in enumerate(["apple", "fish", "ship"]):
    from PIL import ImageChops

    r = chosen[name]
    a = Image.open(out / name / "source.png").convert("RGB")
    b = Image.open(out / name / (r["level"] + ".png")).convert("RGB")
    delta = ImageChops.invert(
        ImageChops.difference(a, b).point(lambda x: min(255, 6 * x))
    )
    y = 66 + j * 390
    for i, picture in enumerate((a, b, delta)):
        x = 18 + i * 436
        draw.rectangle((x, y, x + 411, y + 340), fill="white")
        image.paste(picture.resize((340, 340), Image.Resampling.LANCZOS), (x + 36, y))
    summary = f"{name.upper()}    /    {r['strokes']} strokes      ·      {r['brz_bytes']} B archive      ·      {r['tokens']} tokens      ·      Ink Dice {float(r['ink_dice']):.2%}"
    draw.text((26, y + 350), summary, font=font, fill="#163c36")
image.save(out / "comparison.png")
