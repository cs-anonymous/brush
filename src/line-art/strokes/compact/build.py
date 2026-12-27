"""Assemble an offline editor and a portable decoder with both sets of scores."""

from pathlib import Path
import json
import zipfile
from PIL import Image

root = Path(__file__).resolve().parent
titles = {
    "8676015": "绝区零 · 星见雅",
    "yae": "原神 · 八重神子",
    "9344357": "原神 · 三格插画",
    "9775430": "鸣潮 · 椿与漂泊者",
    "12595683": "终末地 · 角色立绘",
    "12399251": "原神 · 双人近景",
    "8653296": "绝区零 · 对话漫画",
    "photo": "NASA · 宇航员",
}
files = {
    k: dict(
        title=v,
        **{
            mode: (root / mode / f"{k}.brush").read_text()
            for mode in ["fine", "smooth"]
        },
    )
    for k, v in titles.items()
}
(root / "index.html").write_text(
    (root / "viewer.template")
    .read_text()
    .replace("__DATA__", json.dumps(files, ensure_ascii=False))
)
out = Image.new("RGB", (1200, 780), "white")
for j, (k, box) in enumerate(
    [("8676015", (340, 70, 740, 460)), ("9775430", (280, 175, 680, 565))]
):
    for i, v in enumerate([f"../{k}-render.png", f"fine/{k}.png", f"smooth/{k}.png"]):
        out.paste(Image.open(root / v).crop(box), (400 * i, 390 * j))
out.save(root / "comparison.png")
with zipfile.ZipFile(root / "B3.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for pattern in ["*/*.brush", "*.csv", "README.md", "index.html", "comparison.png"]:
        for f in root.glob(pattern):
            z.write(f, str(f.relative_to(root)))
    for name in ["tsv.py", "brush.py", "b3.py"]:
        z.write(root.parents[2] / "brush" / name, name)
