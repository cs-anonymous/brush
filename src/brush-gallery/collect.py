"""Collect general-rated illustrations for local comparison. Keep attribution."""

from pathlib import Path
import subprocess
from urllib.parse import quote
import json
import time
import io
from PIL import Image
from concurrent.futures import ThreadPoolExecutor

out = Path(__file__).resolve().parents[2] / "build/brush-gallery"
games = {
    "genshin_impact": "原神",
    "wuthering_waves": "鸣潮",
    "zenless_zone_zero": "绝区零",
    "arknights:_endfield": "明日方舟：终末地",
    "honkai:_star_rail": "崩坏：星穹铁道",
    "arknights": "明日方舟",
    "blue_archive": "蔚蓝档案",
    "fate/grand_order": "命运－冠位指定",
    "reverse:1999": "重返未来：1999",
    "honkai_impact_3rd": "崩坏3",
    "punishing:_gray_raven": "战双帕弥什",
    "girls'_frontline": "少女前线",
}


def fetch(url):
    return subprocess.check_output(["curl", "-fsSL", "--max-time", "40", url])


def download(item):
    g, p = item
    folder = out / str(p["id"])
    if (folder / "info.json").exists():
        return True
    for url in dict.fromkeys([p.get("large_file_url"), p.get("file_url")]):
        if not url:
            continue
        try:
            data = fetch(url)
            im = Image.open(io.BytesIO(data))
            im.load()
            folder.mkdir(exist_ok=True)
            name = "original." + im.format.lower()
            (folder / name).write_bytes(data)
            meta = dict(
                game=games[g],
                id=p["id"],
                artist=p["tag_string_artist"],
                source=p["source"],
                url=url,
                original=name,
                characters=p["tag_string_character"],
            )
            (folder / "info.json").write_text(json.dumps(meta, ensure_ascii=False))
            print(g, p["id"], im.size, flush=True)
            return True
        except Exception as e:
            print(str(e)[:80], flush=True)
    return False


def main():
    out.mkdir(parents=True, exist_ok=True)
    ids = set()
    pool = ThreadPoolExecutor(5)
    jobs = []
    for g in games:
        try:
            url = (
                "https://danbooru.donmai.us/posts.json?tags="
                + quote(g, safe="")
                + "+rating%3Ageneral+order%3Ascore&limit=100"
            )
            posts = json.loads(fetch(url))
            print(g, len(posts), flush=True)
            artists = set()
            for p in posts:
                tags = set(p["tag_string_general"].split())
                if (
                    p["rating"] != "g"
                    or p["file_ext"] not in ("jpg", "png")
                    or tags.intersection(
                        "comic monochrome greyscale sketch lineart text_focus cosplay photo realistic meme chibi parody multiple_views character_sheet swimsuit cleavage underwear bikini barefoot 4koma crossover 3d".split()
                    )
                ):
                    continue
                if (
                    not 0.5 < p["image_width"] / p["image_height"] < 2
                    or max(p["image_width"], p["image_height"]) < 1000
                ):
                    continue
                if (
                    p["id"] in ids
                    or not p["tag_string_artist"]
                    or p["tag_string_artist"] in artists
                ):
                    continue
                ids.add(p["id"])
                artists.add(p["tag_string_artist"])
                jobs.append(pool.submit(download, (g, p)))
                if len(artists) >= 10:
                    break
        except Exception as e:
            print(g, e, flush=True)
        time.sleep(1)
    print(sum(j.result() for j in jobs))


if __name__ == "__main__":
    main()
