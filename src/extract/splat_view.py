"""Export Liu open-curve parameters and compare with the official CUDA renderer."""

import base64
import csv
import json
from pathlib import Path
import sys

import cv2
import numpy as np

from paths import here, keys, liu, prior, root

dest = root / "splat"


def overlap(ref, b):
    a, b = 255.0 - ref, 255.0 - b
    return round(2 * np.minimum(a, b).sum() / (a.sum() + b.sum()), 6)


def export():
    import torch

    sys.path.insert(0, str(liu))
    from gaussianimage_cholesky_svg import GaussianImage_Cholesky
    from torchvision.transforms.functional import to_pil_image

    device = torch.device("cuda:0")
    dest.mkdir(exist_ok=True)
    with torch.no_grad():
        for k in keys:
            f = next(
                liu.glob(f"checkpoints/DIV2K/*_15000_*/{k}/gaussian_model.pth.tar")
            )
            state = torch.load(f, map_location=device, weights_only=True)
            n = len(state["_control_points"])
            model = GaussianImage_Cholesky(
                opt_type="adan",
                num_curves=n,
                H=1024,
                W=1024,
                BLOCK_H=16,
                BLOCK_W=16,
                device=device,
                lr=0.005,
                mode="unclosed",
                bezier_degree=3,
                quantize=False,
            ).to(device)
            # Unused training tensors still have the pre-pruning length of 512.
            for name in (
                "_control_points",
                "_features_dc",
                "_opacity",
                "_depth",
                "_scaling",
            ):
                getattr(model, name).copy_(state[name])
            model.iter = 15000
            model.eval()
            rgb = model._features_dc.clamp(0, 1)
            white = rgb.mean(1) > 0.95
            params = torch.cat(
                [
                    model._control_points.flatten(1),
                    rgb,
                    model._opacity.sigmoid(),
                    (model._scaling + 0.5).abs(),
                    model._depth.sigmoid(),
                ],
                dim=1,
            )
            assert params.shape == (n, 28) and torch.isfinite(params).all()
            params.cpu().numpy().astype("<f4").tofile(dest / f"{k}.bin")
            for mode in ["full", "hide"]:
                if mode == "hide":
                    model._opacity[white] = -100
                out = dest / f"{k}-{mode}.png"
                to_pil_image(model()["render"][0]).save(out)
                if mode == "full":
                    original = (
                        liu
                        / f"output/bezier_splatting_unclosed_our_512/DIV2K/{k}/final.png"
                    )
                    assert np.array_equal(
                        cv2.imread(str(out)), cv2.imread(str(original))
                    )
                print(
                    k,
                    mode,
                    n,
                    int(white.sum()),
                    overlap(
                        cv2.imread(str(prior / f"inputs/{k}.png"), 0),
                        cv2.imread(str(out), 0),
                    ),
                    flush=True,
                )


def page():
    rows = {}
    for k in keys:

        def encode(file):
            return base64.b64encode(file.read_bytes()).decode("ascii")

        rows[k] = dict(
            data=encode(dest / f"{k}.bin"),
            jkl=encode(prior / f"inputs/{k}.png"),
            orig=encode(root / k / "original.png"),
            cuda=encode(dest / f"{k}-full.png"),
            brush=(root / k / "segments.brush").read_text(),
        )
    engine = (
        (here / "src/brush-gallery/renderer.js")
        .read_text()
        .split("// Only the viewport")[0]
    )
    (dest / "index.html").write_text(
        Path(__file__)
        .with_suffix(".html")
        .read_text()
        .replace("/*ENGINE*/", engine)
        .replace("/*SPLAT*/", Path(__file__).with_name("splat.js").read_text())
        .replace("DATA_JSON", json.dumps(rows))
    )


def check():
    from playwright.sync_api import sync_playwright

    rows = []
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/usr/bin/google-chrome")
        p = b.new_page(viewport={"width": 1420, "height": 920})
        errors = []
        p.on("pageerror", lambda e: (errors.append(e), print(e)))
        p.goto((dest / "index.html").as_uri())

        def wait():
            p.wait_for_function(
                "!frame&&Object.values(images).every(im=>im.naturalWidth)",
                timeout=10000,
            )

        def render(key, size=1024, cx=512, cy=512, s=1, height=1024):
            png = p.evaluate(
                """([key,w,h,cx,cy,s])=>{
            const c=document.createElement("canvas"); c.width=w;c.height=h
            draw(c,key,cx,cy,s);return c.toDataURL().split(',')[1]}""",
                [key, size, height, cx, cy, s],
            )
            return cv2.imdecode(np.frombuffer(base64.b64decode(png), np.uint8), 1)

        for k in keys:
            p.select_option("#art", k)
            wait()
            ref = cv2.imread(str(prior / f"inputs/{k}.png"), 0)
            for mode, key in [("full", "gs"), ("hide", "hide"), ("ensemble", "brush")]:
                pred = render(key)
                gray = cv2.cvtColor(pred, cv2.COLOR_BGR2GRAY)
                if key == "brush":
                    score = overlap(ref, gray)
                    mae = ""
                else:
                    native = cv2.imread(str(dest / f"{k}-{mode}.png"))
                    mae = round(float(cv2.absdiff(native, pred).mean()), 5)
                    score = overlap(ref, cv2.cvtColor(native, cv2.COLOR_BGR2GRAY))
                row = [k, mode, score, overlap(ref, gray), mae]
                rows.append(row)
                print(row, flush=True)
                cv2.imwrite(str(dest / f"{k}-{key}-web.png"), pred)
            if k == keys[0]:
                p.screenshot(path=dest / "preview.png")
                for m in ["compare", "white", "official", "orig", "solo"]:
                    p.click(f'[data-mode="{m}"]')
                    wait()
                p.click("#detail")
                wait()
                p.uncheck("#keep")
                wait()
                assert p.evaluate("views[0].label.textContent===names.hide")
                p.check("#keep")
                wait()
                for key in ("gs", "brush", "jkl", "hide"):
                    img = render(key, 1440, 615, 504, 1.875, 660)
                    cv2.imwrite(str(dest / f"eyes-{key}.png"), img)
                    img = render(key, 1200, 454, 517, 4, 600)
                    cv2.imwrite(str(dest / f"lid-{key}.png"), img)
        assert not errors, errors
        b.close()
    with (here / "metrics/splat.csv").open("w") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            ["id", "method", "reference_overlap", "browser_overlap", "web_cuda_mae_255"]
        )
        w.writerows(rows)


if __name__ == "__main__":
    if "--export" in sys.argv:
        export()
    else:
        page()
        check()
