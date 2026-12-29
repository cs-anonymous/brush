"""Image input adapters. The Fill engine only sees immutable Brush records."""

import io
from pathlib import Path
import sys
import tempfile

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from . import ROOT
from .ink import Ink, N, b3, b6, blank, pack, scale
from .pipeline import align

MAX_BYTES=16*1024*1024
MAX_PIXELS=24000000


def decode(raw):
    if not raw or len(raw)>MAX_BYTES:
        raise ValueError("文件为空或大于 16 MB")
    try:
        with Image.open(io.BytesIO(raw),formats=["PNG","JPEG","WEBP"]) as im:
            if im.width*im.height>MAX_PIXELS or max(im.size)>16384:
                raise ValueError("图片超过 2400 万像素或单边大于 16384 像素")
            if getattr(im,"is_animated",False):
                raise ValueError("请上传静态图片")
            im=ImageOps.exif_transpose(im)
            if min(im.size)<8 or max(im.size)>min(im.size)*64:
                raise ValueError("图片过小或过长，请先裁剪")
            im.load()
            return im.copy()
    except (UnidentifiedImageError,OSError,Image.DecompressionBombError,SyntaxError) as e:
        raise ValueError("无法读取图片，请选择完整的 PNG、JPEG 或 WebP 文件") from e


def chains(mask):
    """Read an 8-connected skeleton, stopping at junctions; suppress diagonal shortcuts."""
    idx=set(np.flatnonzero(mask).tolist())
    width=mask.shape[1]
    def neighbors(i):
        for d in (-1,1,-width,width):
            if i+d in idx:
                yield i+d
        for x in (-1,1):
            for y in (-width,width):
                if i+x not in idx and i+y not in idx and i+x+y in idx:
                    yield i+x+y
    adj={i:list(neighbors(i)) for i in idx}
    seen=set()
    for first in sorted(idx,key=lambda k:(len(adj[k])==2,k)):
        for j in adj[first]:
            if (first,j) in seen:continue
            path=[first]
            prev=first
            while True:
                seen.add((prev,j))
                seen.add((j,prev))
                path.append(j)
                if len(adj[j])!=2 or j==first:break
                a,b=adj[j]
                prev,j=j,b if a==prev else a
            if len(path)>=6:
                yield np.array(path)


def quick(src,box):
    """Small CPU-only input when no external models are installed."""
    from skimage.morphology import skeletonize
    gray=cv2.cvtColor(src,cv2.COLOR_RGB2GRAY)
    gray=cv2.GaussianBlur(gray,(3,3),.5)
    vals=[]
    for d in (5,11):
        closed=cv2.morphologyEx(gray,cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(d,d)))
        vals.append(closed-gray)
    valley=np.maximum(vals[0],vals[1]*.78)
    x,y,u,v=box
    mask=np.zeros_like(gray)
    mask[y:v,x:u]=valley[y:v,x:u]>22
    mask[[0,-1]]=0
    mask[:,[0,-1]]=0
    if mask.mean()>.2:
        mask=(mask&(valley>=np.percentile(valley,88))).astype("u1")
    radius=cv2.distanceTransform(mask,cv2.DIST_L2,5)
    seq=sorted(chains(skeletonize(mask)),key=lambda p:-len(p)*valley.ravel()[p].mean())
    paths=[]
    budget=0
    for line in seq[:680]:
        if budget>42000:break
        q=np.column_stack(np.divmod(line,N)[::-1]).astype("f")+.5
        keep=cv2.approxPolyDP(q, .86, False).reshape(-1,2)
        if len(keep)<2:continue
        xy=b6.split(np.rint(keep*4).astype(int),26)*.25
        d=b3.arclength(q)
        t=np.rint(np.linspace(0,50,min(7,int(d[-1]/22)+2)))/50
        r=np.interp(t*d[-1],d,radius.ravel()[line])*1.42+.5
        a=np.interp(t*d[-1],d,valley.ravel()[line])/118+.22
        paths.append((xy*scale,t,np.clip(r*scale,.9,5.),np.clip(a,.18,.986),.28))
        budget+=len(line)
    return pack(paths, [[] for _ in paths]) if paths else blank()


def has_models():
    return all((ROOT/"build"/f).exists() for f in (
        "extract/JKLinenet/model/jkl_v1.pt",
        "strokes/InvolutionStrokeVectorization-main/main/centerline_checkpoint.pt",
        "strokes/InvolutionStrokeVectorization-main/main/intersection_checkpoint.pt",
        "fusion/brush-gauss/model.so",
        "fusion/brush-gauss/strips/strip.so",
    ))


def restore(im, progress):
    """Optional local model stack. Runs in an isolated, disposable process."""
    import torch
    from .restore import from_vmv
    sys.path.insert(0,str(ROOT/"build/extract/JKLinenet"))
    from jkl import load_jkl,infer_whole_page,prob_to_lineart_u8
    import vector
    from clean_vector import process
    from threading import Lock
    rgba=im.convert("RGBA")
    rgb=Image.new("RGB",im.size,"white")
    rgb.paste(rgba,mask=rgba.getchannel("A"))
    image=ImageOps.pad(rgb,(1024,1024),method=Image.Resampling.LANCZOS,color="white")
    device="cuda:0" if torch.cuda.is_available() else "cpu"
    model=load_jkl(ROOT/"build/extract/JKLinenet/model/jkl_v1.pt",device=device)
    line=prob_to_lineart_u8(infer_whole_page(model,np.asarray(image).copy(),device=device))
    if (line<200).sum()<20:
        return blank()
    progress("centres")
    with tempfile.TemporaryDirectory(prefix="brush-ink-") as work:
        d=Path(work)
        Image.fromarray(line).save(d/"line.png")
        vector.init(Lock())
        process(d/"line.png")
        progress("restore")
        return from_vmv(d/"final.brush",line)


def convert(im, preset, mode, progress=lambda _:None):
    from .pipeline import project
    src,box=align(im)
    progress("lines")
    if mode=="restore":
        if not has_models():
            raise ValueError("这台设备没有安装精细提线模型")
        text,paint=restore(im,progress)
    elif mode=="cpu":
        text,paint=quick(src,box)
    else:
        raise ValueError("不支持的提线方式")
    return project(src,box,Ink.read(text,paint),preset,progress)
