"""Check the selected files and build an independent, offline score inspector."""

from pathlib import Path
import csv
import base64
import json
import cairocffi as ca
import numpy as np
import cv2
from PIL import Image, ImageChops, ImageDraw, ImageFont
import tsv
from benchmark import tokens, metrics, write_csv
from contours import add_path
from import_art import read_art, encode

OUT = Path("results-tsv")
NAMES = dict(
    hero="全身漫画 · Wikipe-tan",
    group="坎特伯雷故事集 · 宴会",
    manga_girl="漫画头像",
    blue_girl="蓝发少女",
    fall_scene="秋日林地",
    apple="苹果",
    moscow="莫斯科",
    ink="手写 Ink",
    cell="细胞结构",
    fish="鱼",
    animal="动物",
    ball="球",
    boots="靴子",
    chocolate_cake="巧克力蛋糕",
    coffee="咖啡",
    earth="地球",
    eiffel_tower="埃菲尔铁塔",
    elephant="大象",
    fuji="富士山",
    golden_gate="金门大桥",
    laptop="笔记本电脑",
    monkey="猴子",
    ship="帆船",
    sydney_opera="悉尼歌剧院",
    wine="葡萄酒",
)


def outline(row, g, q, art):
    if not art:
        _, p = tsv.pen(row, g, q)
        xy = p[:, :2]
    else:
        c = ca.Context(ca.RecordingSurface(ca.CONTENT_COLOR_ALPHA, None))
        add_path(c, row["G"].removeprefix("+ "), g)
        xy = np.array([pt for cmd, pt in c.copy_path_flat() if pt])
    return (
        np.rint(cv2.approxPolyDP(xy.astype(np.float32), 0.45, False))
        .astype(int)
        .flatten()
        .tolist()
    )


def picture(path):
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def verify(r):
    folder = OUT / r["name"]
    data = (folder / "score.tsv").read_text()
    g, q, rows, defs = tsv.parse(data)
    assert tokens(data) == int(r["tokens"]) and len(rows) == int(r["paths"])
    assert len(data.encode()) == int(r["tsv_bytes"])
    ref = cv2.imread(str(folder / "source.png"))[:, :, ::-1].copy()
    rec = tsv.image(data)
    assert np.array_equal(rec, cv2.imread(str(folder / "rebuild.png"))[:, :, ::-1])
    for k, v in metrics(ref, rec).items():
        assert float(r[k]) == v
    art = r["kind"] == "art"
    if art:
        f = Path("samples/art") / (r["name"] + ".svg")
        paths, d, source, n = read_art(f)
        assert np.array_equal(source, ref)
        base, n0 = encode(paths, d, g, None, reuse=False)
        assert n0 == n
        r["same_grid_full_tokens"] = tokens(base)
        r["before_reuse_tokens"] = tokens(
            encode(paths, d, g, float(r["tolerance"]), reuse=False)[0]
        )
        assert encode(paths, d, g, float(r["tolerance"])) == (data, int(r["points"]))
    else:
        absolute = []
        for row in rows:
            geom = " ".join(tsv.pair(p) for p in tsv.anchors(row, 1).astype(int))
            absolute.append(row | dict(G=geom))
        full = tsv.score(g, q, absolute)
        assert np.array_equal(tsv.image(full), rec)
        r["absolute_tokens"] = tokens(full)
    singles = [] if art else [tsv.score(g, q, [row]) for row in rows]
    return dict(
        pen_lines=singles,
        pen_cost=[tokens(txt) for txt in singles],
        line_cost=[
            tokens(txt + "\n")
            for txt in data.splitlines()
            if not txt.startswith(("!", "*"))
        ],
        **r,
        title=NAMES[r["name"]],
        data=data,
        xy=[outline(row, g, q, art) for row in rows],
        ref=picture(folder / "source.png"),
        rec=picture(folder / "rebuild.png"),
    )


def summary(chosen):
    canvas = Image.new("RGB", (1380, 1615), "#f5f4ef")
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.truetype("DejaVuSans.ttf", 21)
    small = ImageFont.truetype("DejaVuSans.ttf", 17)
    title = ImageFont.truetype("DejaVuSans-Bold.ttf", 25)
    for i, label in enumerate(
        ["Source render", "Brush B2   /   TSV", "Absolute error  × 6"]
    ):
        draw.text((25 + 454 * i, 20), label, font=title, fill="#143b34")
    for j, name in enumerate(["hero", "group", "fall_scene"]):
        r = chosen[name]
        a, b = (
            Image.open(OUT / name / (n + ".png")).convert("RGB")
            for n in ["source", "rebuild"]
        )
        delta = ImageChops.invert(
            ImageChops.difference(a, b).point(lambda x: min(255, x * 6))
        )
        y = 72 + 500 * j
        for i, p in enumerate([a, b, delta]):
            canvas.paste(
                p.resize((440, 440), Image.Resampling.LANCZOS), (16 + i * 454, y)
            )
        label = ["Wikipe-tan", "Canterbury", "Autumn"][j]
        draw.text(
            (22, y + 450),
            f"{label}    /    {int(r['paths']):,} contours     ·     {int(r['tokens']):,} tokens     ·     Ink Dice {float(r['ink_dice']):.2%}     ·     SSIM {float(r['ssim']):.5f}",
            font=font,
            fill="#143b34",
        )
    draw.text(
        (19, 1576),
        "Wikipe-tan adapted from Kasuga & Editor at Large (CC BY-SA 3.0)   /   Canterbury: DemonDays64 (CC0)   /   Autumn: AbiClipart (PD)",
        font=small,
        fill="#45605a",
    )
    canvas.save(OUT / "comparison.png")


if __name__ == "__main__":
    chosen = {
        r["name"]: r
        for file in ["art", "pen"]
        for r in csv.DictReader((OUT / (file + ".csv")).open())
        if r["selected"]
    }
    assert chosen.keys() == NAMES.keys()
    items = [verify(chosen[k]) for k in NAMES]
    write_csv(OUT / "selected.csv", list(chosen.values()))
    summary(chosen)
    template = Path("tsv.template.html").read_text()
    (OUT / "index.html").write_text(
        template.replace(
            "/*SCORES*/", json.dumps(items, ensure_ascii=False, separators=(",", ":"))
        )
    )
    print("Verified", len(items), "renderings")
