"""Build the offline line-only comparison after running lineart.py."""

import json
from pathlib import Path
import cv2

ROOT = Path(__file__).resolve().parent / "results-lines"
# Post ID, extraction threshold, title, artist tag, publication or index.
SAMPLES = [
    (
        8676015,
        33,
        "绝区零 · 星见雅",
        "clearite",
        "https://twitter.com/Clearite/status/1875965474300911954",
    ),
    (
        9775430,
        54,
        "鸣潮 · 椿与漂泊者",
        "dl_(dl_6ix)",
        "https://twitter.com/__de_la/status/1866075998493782083",
    ),
    (
        9344357,
        52,
        "原神 · 三格插画",
        "elinanoodles",
        "https://www.pixiv.net/artworks/124792089",
    ),
    (
        12595683,
        35,
        "明日方舟：终末地 · 角色立绘",
        "canxue_huanxiang",
        "https://danbooru.donmai.us/posts/12595683",
    ),
    (
        12399251,
        50,
        "原神 · 双人近景",
        "nuwy333",
        "https://x.com/NW_338/status/2111422348222140593",
    ),
    (
        8653296,
        70,
        "绝区零 · 对话漫画",
        "the_freakin_yui",
        "https://twitter.com/the_freakin_yui/status/1873659821603651777",
    ),
]


def build():
    cards = []
    for i, (pid, threshold, title, author, url) in enumerate(SAMPLES, 1):
        folder = ROOT / str(pid)
        stats = json.loads((folder / "metrics.json").read_text())
        a, b = [
            cv2.imread(str(folder / name), 0) for name in ("source.png", "binary.png")
        ]
        cv2.imwrite(str(folder / "diff.png"), 255 - cv2.absdiff(a, b))
        cards.append(
            f"""<section>
        <small>0{i} / 06　 ·　 <a href="{url}">{author}</a>　 ·　 <a href="https://danbooru.donmai.us/posts/{pid}">来源记录</a>　 ·　 提线阈值 {threshold}</small>
        <h2>{title}</h2>
        <p>{stats['strokes']:,} 笔　 {stats['tokens']:,} Token　 黑白 Dice {stats['binary_dice']:.2%}　 抗锯齿 Dice {stats['dice']:.2%}</p>
        <div class="pair">
        <figure><figcaption>提取线稿 · 参照</figcaption><a href="{pid}/source.png"><img alt="提取线稿" src="{pid}/source.png"></a></figure>
        <figure><figcaption><select aria-label="对照模式" onchange="swap(this,{pid})">
        <option value="binary">纯黑白重建</option><option value="render">抗锯齿重建</option><option value="diff">黑白差异 · 黑点表示不同</option></select></figcaption>
        <a href="{pid}/binary.png"><img alt="画谱对照" src="{pid}/binary.png"></a></figure></div>
        <a download href="{pid}/score.tsv">下载 W / G 画谱 ↓</a></section>"""
        )
    (ROOT / "index.html").write_text(
        """<!doctype html><html lang="zh"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1"><title>Brush · 黑白线稿</title>
    <style>
    body{font:16px/1.6 system-ui;background:#f5f4f0;color:#202327;margin:4vw auto;width:93%;max-width:1600px}
    section{border-top:1px solid #aaa;margin:32px 0;padding:22px 0}h1,h2,p{margin:6px 0}
    .pair{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:16px 0}
    figure{background:white;margin:0}figcaption{padding:10px 16px;height:32px}img{display:block;width:100%}
    a,small{color:#206159}select{font:inherit;background:white;border:1px solid #ccc;border-radius:4px}
    @media(max-width:700px){.pair{grid-template-columns:1fr}}
    </style><h1>Brush / 黑白线稿</h1>
    <p>只用黑色圆笔。每幅以提取稿为参照，点击查看原尺寸。切换右图可检查断线和多画的笔迹。</p>
    <script>function swap(s,id){let a=s.closest('figure').querySelector('a');a.href=id+'/'+s.value+'.png';a.firstChild.src=a.href}</script>
    """
        + "".join(cards)
        + "</html>"
    )


if __name__ == "__main__":
    build()
