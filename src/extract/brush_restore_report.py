"""Compare the constrained fit against tails and the earlier high-detail guard."""

import base64
import numpy as np
import csv
import json
from zipfile import ZipFile, ZIP_DEFLATED

import cv2
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

from brush_gauss import here, overlap
from brush_budget import centers
from brush_gauss_report import prepare, prefix_for, gray
from brush_order_report import panel
from brush_restore import folder


def compare(page, k, other=False):
    side = 380
    sheet = Image.new("RGB", (4 * (side + 8) + 8, 2 * side + 72), "#e5edeb")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("msyh.ttc", 19)
    page.click("#otherEye" if other else "#eye")
    for i, (tag, label) in enumerate(
        [
            ("jkl", "目标线稿"),
            ("guard", "保守接笔"),
            ("tails", "上轮"),
            ("restore", "多笔拟合"),
        ]
    ):
        x = 8 + i * (side + 8)
        if i:
            page.select_option("#variant", tag)
            n, p = page.evaluate("[strokes.length,model.points]")
            label += f"  /  {n} 笔  {p} 点"
        draw.text((x + 5, 13), label, font=font, fill="#174a43")
        for j in range(2):
            if not i:
                page.select_option("#ref", "jkl" if j else "orig")
            if page.evaluate("axes") != (j == 0):
                page.click("#axes")
            sheet.paste(
                panel(page, "c" if i else "a").resize(
                    (side, side), Image.Resampling.LANCZOS
                ),
                (x, 56 + j * (side + 8)),
            )
    suffix = "other" if other else "compare"
    sheet.save(folder / f"{k}-{suffix}.png")


def report():
    rows = [
        r for r in prepare(restore=True) if r["mode"] in ("guard", "tails", "restore")
    ]
    with (
        sync_playwright() as pw,
        ZipFile(folder / "paths.zip", "w", ZIP_DEFLATED) as archive,
    ):
        b = pw.chromium.launch(executable_path="/usr/bin/google-chrome")
        p = b.new_page(viewport={"width": 1550, "height": 900})
        errors = []
        p.on("pageerror", errors.append)
        p.goto((folder / "index.html").as_uri())
        p.wait_for_function("row.tailsImage.complete && row.jkl.complete")
        assert (
            p.input_value("#variant") == "restore"
            and p.input_value("#compare") == "tails"
        )
        p.screenshot(path=folder / "preview.png")
        p.click("#triple")
        assert p.evaluate("model.strips[selection].some(g=>g.fragments.length===3)")
        p.screenshot(path=folder / "triple.png")
        p.click("#brow")
        assert p.evaluate("strokes[selection].gaps.length===2")
        p.screenshot(path=folder / "brow.png")
        p.evaluate("window.original=surface.toDataURL()")
        p.click("#reveal")
        assert p.evaluate("surface.toDataURL()!==original")
        p.click("#clear")
        assert p.evaluate("surface.toDataURL()===original")
        p.select_option("#compare", "tails")
        for row in rows:
            k, tag = row["image"], row["mode"]
            p.select_option("#art", k)
            p.select_option("#variant", tag)
            p.wait_for_function(
                "row.tailsImage.complete && row.jkl.complete && row.orig.complete"
            )
            path = prefix_for(k, tag)
            meta = json.loads(path.with_suffix(".json").read_text())
            sizes = (
                [len(s["ids"]) for group in meta["strips"] for s in group]
                if tag != "guard"
                else []
            )
            row.update(
                pairs=sizes.count(2),
                triples=sizes.count(3),
                end_links=row["merges"] - sum(n - 1 for n in sizes),
            )
            data = p.evaluate("surface.toDataURL().split(',')[1]")
            web = cv2.imdecode(np.frombuffer(base64.b64decode(data), np.uint8), 0)
            row["web_mae_255"] = round(
                cv2.absdiff(web, gray(path.with_suffix(".png"))).mean(), 6
            )
            row["web_overlap"] = overlap(
                gray(here / f"build/prior/inputs/{k}.png"), web
            )
            assert row["web_mae_255"] < 0.05
            if tag == "restore":
                assert min(row["overlap"], row["web_overlap"]) > 0.9
                assert not row["sharp"] and not row["sharp_runs"]
                for x, y in centers[k]:
                    roi = np.s_[y - 72 : y + 72, x - 110 : x + 110]
                    assert (
                        overlap(
                            gray(here / f"build/prior/inputs/{k}.png")[roi], web[roi]
                        )
                        > 0.9
                    )
                compare(p, k)
                compare(p, k, True)
                for ext in (".brush", ".paint", ".json"):
                    archive.write(path.with_suffix(ext), path.name + ext)
        p.set_viewport_size({"width": 390, "height": 830})
        assert p.evaluate("document.documentElement.scrollWidth<=390")
        assert not errors, errors
        b.close()
    with (here / "metrics/brush-restore.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    report()
