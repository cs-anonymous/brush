"""Check the ordering experiment and export aligned centerlines and ink."""

import base64
import csv
import io
from zipfile import ZIP_DEFLATED, ZipFile

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

from brush_gauss import here, keys
from brush_gauss_report import gray, ordered, prefix_for, prepare
from brush_order import directory

modes = ["structure", *ordered]


def panel(page, canvas):
    data = page.evaluate(f"el('{canvas}').toDataURL().split(',')[1]")
    return Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")


def comparison(page, k):
    # Use the same viewport for every image and both display modes.
    if k == keys[0]:
        page.evaluate("view(465,462,3.4)")
    else:
        page.click("#eye")
    labels = ["原图  /  JKL 线稿", "先预接", "先清理", "保护小轮廓", "再延后删短线"]
    side = 352
    sheet = Image.new("RGB", (5 * (side + 8) + 8, 2 * side + 72), "#e5edeb")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("msyh.ttc", 20)
    for i, label in enumerate(labels):
        x = 8 + i * (side + 8)
        draw.text((x + 6, 12), label, font=font, fill="#174a43")
        if i:
            page.select_option("#variant", modes_for_panel[i - 1])
        for row in range(2):
            if not i:
                page.select_option("#ref", "jkl" if row else "orig")
            if page.evaluate("axes") != (row == 0):
                page.click("#axes")
            image = panel(page, "c" if i else "a")
            sheet.paste(
                image.resize((side, side), Image.Resampling.LANCZOS),
                (x, 56 + row * (side + 8)),
            )
    sheet.save(directory / ("compare.png" if k == keys[0] else f"{k}-compare.png"))


modes_for_panel = ["structure", "early", "protected", "deferred"]


def verify(rows):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome")
        page = browser.new_page(viewport={"width": 1440, "height": 860})
        errors = []
        page.on("pageerror", errors.append)
        page.goto((directory / "index.html").as_uri())
        assert page.input_value("#variant") == "deferred"
        assert page.input_value("#compare") == "structure"
        page.screenshot(path=directory / "preview.png")
        page.click("#brow")
        assert page.evaluate("selection===135 && strokes[selection].gaps.length===2")
        assert page.input_value("#compare") == "unjoined"
        assert page.evaluate("model.origins[selection].join(',')==='48,47,45'")
        page.evaluate("window.cut=surface.toDataURL()")
        page.click("#reveal")
        assert page.evaluate("cut!==surface.toDataURL()")
        page.click("#clear")
        assert page.evaluate("cut===surface.toDataURL()")
        page.select_option("#compare", "structure")
        for k in keys:
            page.select_option("#art", k)
            page.wait_for_function(
                "row.orig.complete && row.jkl.complete && row.structureImage.complete"
            )
            comparison(page, k)
            for row in rows:
                tag = row["mode"]
                if row["image"] != k or tag not in [*modes_for_panel, "both"]:
                    continue
                page.select_option("#variant", tag)
                data = page.evaluate("surface.toDataURL().split(',')[1]")
                web = cv2.imdecode(np.frombuffer(base64.b64decode(data), np.uint8), 0)
                cpu = gray(prefix_for(k, tag).with_suffix(".png"))
                row["web_mae_255"] = round(cv2.absdiff(cpu, web).mean(), 6)
                assert row["web_mae_255"] < 0.05
        assert not errors, errors
        browser.close()


def report(rows):
    rows = [r for r in rows if r["mode"] in modes]
    verify(rows)
    with (here / "metrics/brush-order.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    with ZipFile(directory / "paths.zip", "w", ZIP_DEFLATED) as z:
        for mode in modes:
            subset = [r for r in rows if r["mode"] == mode]

            def total(key):
                return sum(r[key] for r in subset)

            print(
                mode,
                [
                    total(key)
                    for key in (
                        "strokes",
                        "points",
                        "short",
                        "sharp_runs",
                        "cuts",
                        "merges",
                    )
                ],
                total("parallel_samples") / total("visible_samples"),
                total("overlap") / 3,
                total("eye_overlap") / 3,
                subset[0]["eye_overlap"],
            )
            for k in keys:
                for ext in ("brush", "paint"):
                    src = prefix_for(k, mode).with_suffix("." + ext)
                    z.write(src, f"{k}-{mode}.{ext}")


if __name__ == "__main__":
    report(prepare(order=True))
