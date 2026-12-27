from pathlib import Path
import base64
import csv
import cv2
import numpy as np
from optimize import target
import json
import zipfile

root = Path(__file__).resolve().parent
base = root.parent
modes = {
    "even": "精简 · 偶数档",
    "gentle/even": "保峰谷 · 偶数档",
    "gentle/fit": "保峰谷 · 原精度",
    "fit": "精简 · 原精度",
    "../scores": "B6 初次重建",
}
names = [
    "星见雅",
    "八重神子",
    "原神三格",
    "鸣潮双人",
    "终末地",
    "原神双人",
    "绝区零漫画",
    "NASA",
]


def png(a):
    return base64.b64encode(cv2.imencode(".png", a)[1]).decode()


def comparison(k):
    ink = target(k)
    data = {
        "input": {"png": png(cv2.imread(str(root.parents[2] / f"{k}-input.png"), 0))},
        "target": {"png": png(np.rint(255 * (1 - ink)).astype(np.uint8))},
    }
    for mode in modes:
        a = cv2.imread(str(root / mode / f"{k}.png"), 0)
        y = 1 - a.astype(float) / 255
        dice = 2 * np.minimum(ink, y).sum() / (ink.sum() + y.sum())
        with (
            root / ("gentle" if mode.startswith("gentle") else "") / "results.csv"
        ).open() as fp:
            row = next(
                r
                for r in csv.DictReader(fp)
                if r["id"] == k
                and r["fit"] == ("scores" if mode == "../scores" else "fit")
                and r["quantization"] == ("both" if mode.endswith("even") else "raw")
            )
        assert abs(dice - float(row["dice"])) < 1e-10, (k, mode, dice)
        data[mode] = {"png": png(a), "dice": dice}
    return data


files = {}
for k, title in zip(
    "8676015 yae 9344357 9775430 12595683 12399251 8653296 photo".split(),
    names,
    strict=True,
):
    data = {mode: (root / mode / (k + ".brush")).read_text() for mode in modes}
    ref = [line.split("\t")[0] for line in data["../scores"].splitlines()[2:]]
    files[k] = dict(title=title, ref=ref, comparison=comparison(k), **data)
s = (base / "viewer.template").read_text()
s = (
    s[: s.index('<option value="26">')]
    + "".join(f'<option value="{k}">{v}</option>' for k, v in modes.items())
    + s[s.index("</select", s.index('<option value="26">')) :]
)
s = (
    s.replace("B6　笔触实验室", "线宽拟合对照")
    .replace("B5", "B6 初次重建")
    .replace("4 * y]),", "y]),")
    .replace('Number($("mode").value)', "26")
    .replace('value +\n        "\\n**W', 'value +\n        "\\n**W')
)
s = s.replace('$("mode").value +\n        "\\n**W', '26 +\n        "\\n**W').replace(
    '$("mode").value + ".brush"', '$("mode").value.replaceAll("/","-") + ".brush"'
)
s = s.replace(
    "<p>W　线宽曲线</p>", '<p>W　线宽曲线（B6 可编辑值）</p><div id="alpha"></div>'
)
s = s.replace('$("w").value = "";', '$("w").value = ""; $("alpha").textContent="";')
s = s.replace(
    '$("w").value = encode(r.w);',
    """$("w").value = encode(r.w);
        const seq=encode(r.w).split(/[,:]/).map(Number);
        $("alpha").textContent=seq.every(x=>x%2===0&&x<=300) ? "B6A　"+seq.map(x=>["","Y","Z"][Math.floor((x-1)/100)]+"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWX"[(x/2-1)%50]).join("") : "当前含非偶数或超范围值，按 B6 导出";""",
)
s = (
    s.replace(
        "    <article>", (root / "triptych.template").read_text() + "    <article>"
    )
    .replace("  </script>", (root / "triptych.js").read_text() + "  </script>")
    .replace("恢复全图", "恢复编辑全图")
    .replace("B6 · 笔触实验室", "输入线稿与笔画重建对照")
)
(root / "index.html").write_text(
    s.replace("__DATA__", json.dumps(files, ensure_ascii=False))
)
with zipfile.ZipFile(root / "pressure.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for file in root.rglob("*"):
        if (
            file.suffix in [".brush", ".csv", ".md"]
            or file.name == "index.html"
            or file.name == "alpha.py"
        ):
            z.write(file, file.relative_to(root))
    for name in ("b6", "b3", "tsv", "brush"):
        z.write(base.parents[3] / "brush" / (name + ".py"), name + ".py")
