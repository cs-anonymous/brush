"""Build a browsable collection from the private benchmark or your own pictures."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from hashlib import sha256
import json
from pathlib import Path
import time

import cv2
import numpy as np
from PIL import Image

from . import BUILD,ROOT
from .inputs import quick
from .ink import Ink
from .pipeline import PRESETS, align, encode, project
from .restore import GALLERY


def originals():
    from clean_input import faces
    rows=json.loads((GALLERY/"manifest.json").read_text())
    if len(rows)!=32:
        raise ValueError("Expected the 32 benchmark pictures")
    for row in rows:
        key=str(row["id"])
        yield (GALLERY/key/row["original"],dict(
            id=key,artist=row["artist"],title=row["game"],
            source=row["source"],focus=np.rint(np.asarray(faces[key])[0]*3).astype(int).tolist(),
        ))


def local(folder):
    photos=sorted(p for p in folder.iterdir() if p.suffix.lower() in (".png",".webp",".jpg",".jpeg"))
    for j,path in enumerate(photos,1):
        yield path, dict(id=f"{j:02d}",title=path.stem,artist="")


def one(item,*,out,collection,preset):
    cv2.setNumThreads(1)
    path,card=item
    key=card["id"]
    d=out/key
    d.mkdir(parents=True,exist_ok=True)
    with Image.open(path) as im:
        card["dimensions"]=list(im.size)
        src,box=align(im)
    if collection=="benchmark":
        folder=BUILD/"ink"/key
        text=(folder/"ink.brush").read_text()
        paint=(folder/"ink.paint").read_bytes()
        if (folder/"sha256").read_text()!=sha256(text.encode()+paint).hexdigest():
            raise ValueError(f"Changed stroke data for {key}")
    else:
        text,paint=quick(src,box)
    t=time.monotonic()
    data,stats=project(src,box,Ink.read(text,paint),preset)
    code=encode(data)
    (d/"project.json").write_bytes(code)
    image=Image.fromarray(src).crop(box)
    image.save(d/"reference.png",compress_level=8)
    image.thumbnail((432,456),Image.Resampling.LANCZOS)
    image.save(d/"thumb.webp",quality=90)
    # Report measured final quality separately, never the pre-render estimate.
    card.update(size=len(code),stats={k:v for k,v in stats.items() if k not in {"psnr","mae","large","seconds"}})
    print(key,stats["fills"],stats["aux"],round(time.monotonic()-t,2),flush=True)
    return card


def build(items,out,collection,preset,jobs):
    from .native import library
    library()
    items=list(items)
    if not items:
        raise ValueError("No PNG, JPEG or WebP images")
    with ProcessPoolExecutor(jobs) as pool:
        rows=list(pool.map(partial(one,out=out,preset=preset,collection=collection),items))
    manifest=dict(collection=collection,preset=preset,items=rows)
    pending=out/"manifest.tmp"
    pending.write_bytes(encode(manifest))
    pending.replace(out/"manifest.json")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--benchmark",action="store_true")
    source.add_argument("--input",type=Path)
    parser.add_argument("--out",type=Path,default=BUILD/"gallery")
    parser.add_argument("--jobs",type=int,default=4)
    parser.add_argument("--preset",choices=PRESETS,default="balanced")
    args=parser.parse_args()
    if args.benchmark:
        build(originals(),args.out,"benchmark",args.preset,args.jobs)
    else:
        build(local(args.input),args.out,"local",args.preset,args.jobs)


if __name__=="__main__":
    main()
