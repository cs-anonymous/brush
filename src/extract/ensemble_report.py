"""Compare official renders and actual browser-rendered brush files on fixed JKL."""

from collections import Counter
from pathlib import Path
import base64
import csv
import json
import cv2
import numpy as np
from playwright.sync_api import sync_playwright
from paths import keys, here, root, liu, gvs


def prepare():
    data = {}
    for k in keys:
        d = root / k
        counts = json.loads((d / "counts.json").read_text())
        files = {
            "hi": f"../scales/{k}/crop/2048/line.png",
            "weighted": f"{k}/weighted.svg",
            "jkl": f"../prior/inputs/{k}.png",
            "orig": f"{k}/original.png",
            "gvs": str((gvs / f"{k}_0_pred.png").relative_to(root)),
            "liu": str(
                (
                    liu
                    / f"output/bezier_splatting_unclosed_our_512/DIV2K/{k}/final.png"
                ).relative_to(root)
            ),
            "GVS": f"{k}/GVS.svg",
            "Liu": f"{k}/Liu.svg",
        }
        code = {}
        meta = {}
        for m in (
            "base",
            "pruned",
            "classic",
            "fusion",
            "segments",
            "hiBase",
            "hiPruned",
            "hiOther",
            "hiScale",
            "hiMix",
        ):
            files[m] = f"{k}/{m}.brush"
            code[m] = (root / files[m]).read_text()
            meta[m] = json.loads((d / f"{m}.json").read_text())
            assert len(meta[m]) == len(code[m].splitlines()) - 2
        summary = " · ".join(
            f"{s} {n}" for s, n in Counter(x[0] for x in meta["segments"]).items()
        )
        data[k] = dict(
            files=files, code=code, meta=meta, counts=counts, summary=summary
        )
    engine = (
        (here / "src/brush-gallery/renderer.js")
        .read_text()
        .split("// Only the viewport")[0]
    )
    html = (
        Path(__file__)
        .with_name("ensemble.html")
        .read_text()
        .replace("/*ENGINE*/", engine)
        .replace("ROWS_JSON", json.dumps(data))
    )
    (root / "index.html").write_text(html)
    return data


def scores(a, b):
    a, b = 1 - a.astype(float) / 255, 1 - b.astype(float) / 255
    both = np.minimum(a, b).sum()
    return [
        round(x, 6)
        for x in (
            2 * both / (a.sum() + b.sum()),
            both / a.sum(),
            both / b.sum(),
            np.abs(a - b).sum() / a.sum(),
        )
    ]


def main():
    data = prepare()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path="/usr/bin/google-chrome",
            args=["--allow-file-access-from-files"],
        )
        p = browser.new_page(viewport={"width": 1600, "height": 1000})
        errors = []
        p.on("pageerror", lambda e: errors.append(e))
        p.goto((root / "index.html").as_uri())
        for btn in [
            "native",
            "paths",
            "effect",
            "origin",
            "detail",
            "ablation",
            "weight",
            "gap",
            "repair",
        ]:
            p.click("#" + btn)
            p.wait_for_function("ready()")
            p.screenshot(path=root / (btn + ".jpg"), quality=96)
        p.evaluate(
            """()=>{const [u,v]=lines.hiMix.at(-1).points[0];inspect('hiMix',u,v,1)}"""
        )
        p.wait_for_function("ready() && !by('pick').hidden")
        p.click("#omit")
        assert p.evaluate("chosen.hide")
        p.click("#close")
        assert p.evaluate("chosen===null")
        rows = []
        for k, r in data.items():
            p.evaluate("k=>{art.value=k;select()}", k)
            p.wait_for_function("ready()")

            for m in ["gvs", "liu", *r["code"]]:
                f = root / r["files"][m]
                if m in r["code"]:
                    img = p.evaluate(
                        """m=>{const c=document.createElement('canvas');c.width=c.height=1024;draw(c,m,512,512,1024);return c.toDataURL().split(',')[1]}""",
                        m,
                    )
                    b = cv2.imdecode(np.frombuffer(base64.b64decode(img), np.uint8), 0)
                    count = len(r["meta"][m])
                    size = f.stat().st_size
                else:
                    b = cv2.imread(str(f), 0)
                    count = r["counts"]["GVS" if m == "gvs" else "Liu"]
                    size = ""
                a = cv2.imread(
                    str(root / r["files"]["hi" if m.startswith("hi") else "jkl"]), 0
                )
                assert a.shape == b.shape == (1024, 1024)
                regions = {"crop": np.s_[:, :]}
                if k == "8755417":
                    regions.update(
                        left=np.s_[453:600, 307:573],
                        lid=np.s_[482:549, 370:552],
                        right=np.s_[497:670, 700:959],
                        brows=np.s_[347:461, 335:950],
                        hair=np.s_[100:345, 260:970],
                    )
                for roi, s in regions.items():
                    rows.append([k, m, roi, count, size, *scores(a[s], b[s])])
        browser.close()
        assert not errors, errors
    with (here / "metrics/ensemble.csv").open("w") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            [
                "id",
                "method",
                "region",
                "paths_full",
                "brush_bytes",
                "overlap",
                "coverage",
                "precision",
                "relative_L1",
            ]
        )
        w.writerows(rows)


if __name__ == "__main__":
    main()
