"""Compare individual cubic segments, low-impact filtering and keeping one per chain."""

import base64
import json
import subprocess
from pathlib import Path
import cv2
import numpy as np
from playwright.sync_api import sync_playwright
from PIL import Image, ImageDraw, ImageFont
from splat_study import engine, dest, keys, render, write, prior, overlap, mae

src = Path(__file__).parent


def comparison():
    """Show the 160 x 110 windows with the largest sum of changes."""
    out = Image.new("RGB", (1452, 1056), "#d8e1e6")
    font = ImageFont.truetype("NotoSansCJK-Medium.ttc", 23, index=2)
    draw = ImageDraw.Draw(out)
    for i, title in enumerate(["原稿", "清理浅短段", "变化位置 · 红色"]):
        draw.rectangle(
            (i * 486, 0, i * 486 + 479, 53), fill="#0a7567" if i == 1 else "#203645"
        )
        draw.text((i * 486 + 18, 7), title, font=font, fill="white")
    for row, key in enumerate(keys):
        names = ["raw", "clean", "changes"]
        imgs = [Image.open(dest / f"{key}-{name}.png").convert("RGB") for name in names]
        a, b = [np.asarray(im.convert("L")) for im in imgs[:2]]
        scores = cv2.boxFilter(
            cv2.absdiff(a, b), cv2.CV_32F, (160, 110), normalize=False
        )
        scores[:60] = scores[-60:] = 0
        scores[:, :80] = scores[:, -80:] = 0
        y, x = np.unravel_index(np.argmax(scores), scores.shape)
        for i, im in enumerate(imgs):
            crop = im.crop((x - 80, y - 55, x + 80, y + 55))
            out.paste(
                crop.resize((480, 330), Image.Resampling.BILINEAR),
                (486 * i, 54 + row * 336),
            )
    out.save(dest / "clean-comparison.png")


def study(page):
    subprocess.run(
        ["node", "-", *keys],
        input=engine + (src / "splat_clean.js").read_text(),
        text=True,
        cwd=dest,
        check=True,
    )
    page.set_content("<script>" + engine + "</script>")
    summary = []
    for key in keys:
        raw = np.fromfile(dest / f"{key}.bin", "<f4").reshape(-1, 28)
        stats = json.loads((dest / f"{key}-segments.json").read_text())
        stats.sort(key=lambda r: (r["id"], r["seg"]))
        segments = [
            s
            for s in stats
            if s["mass"] < 1
            or (s["peak"] < 0.35 and s["span"] <= 32 and s["mass"] < 12)
        ]
        masks = dict(
            split=[],
            weak=segments,
            clean=segments
            + [
                s
                for s in stats
                if s not in segments
                and not s["white"]
                and s["mass"] < 15
                and (s["peak"] < 0.22 or s["span"] <= 14)
            ],
            strongest=[
                s
                for i, s in enumerate(stats)
                if s["seg"]
                != np.argmax([r["mass"] for r in stats[i // 3 * 3 : i // 3 * 3 + 3]])
            ],
        )
        ref = cv2.imread(str(prior / f"inputs/{key}.png"), 0)
        baseline = cv2.imread(str(dest / f"{key}-raw.png"))
        for name, remove in masks.items():
            filtered = raw.copy()
            for r in remove:
                filtered[r["id"], 23 + r["seg"]] = 0
            if name in ["clean", "weak"]:
                filtered = filtered[np.any(filtered[:, 23:26] > 0, axis=1)]
            payload = base64.b64encode(filtered.tobytes()).decode()
            page.evaluate(
                """([data,name])=>{
              const P=new Float32Array(Uint8Array.from(atob(data),c=>c.charCodeAt(0)).buffer)
              window.models={trial:sample(P,name==='split'||name==='strongest')}
            }""",
                [payload, name],
            )
            img = render(page, "trial")
            cv2.imwrite(str(dest / f"{key}-{name}.png"), img)
            if name == "clean":
                filtered.tofile(dest / f"{key}-clean.bin")
                (dest / f"{key}-cut.json").write_text(
                    json.dumps([r["id"] * 3 + r["seg"] for r in remove])
                )
                diff = cv2.absdiff(img, baseline).max(2)
                heat = (baseline * 0.3 + 255 * 0.7).astype(np.uint8)
                heat[diff >= 4] = [42, 65, 221]
                cv2.imwrite(str(dest / f"{key}-changes.png"), heat)
            row = dict(
                image=key,
                variant=name,
                chains=len(filtered),
                segments=len(raw) * 3 - len(remove),
                removed=len(remove),
                visible_removed=sum(r["mass"] >= 1 for r in remove),
                single=int((np.count_nonzero(filtered[:, 23:26], axis=1) == 1).sum()),
                overlap=overlap(ref, cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)),
                mae=mae(img, baseline),
                diff16=int((cv2.absdiff(img, baseline).max(2) >= 16).sum()),
            )
            print(row, flush=True)
            summary.append(row)
    write("splat-clean", summary)
    comparison()


if __name__ == "__main__":
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/usr/bin/google-chrome")
        study(b.new_page())
        b.close()
