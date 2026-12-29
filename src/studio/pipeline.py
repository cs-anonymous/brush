"""One shared subdivision for every layer of a Brush Studio project."""

import json
from dataclasses import dataclass
from time import perf_counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components

from .ink import Ink,N
from .native import planar
from . import paint, shading
from .topology import geometry, snap, validate


@dataclass(frozen=True)
class Settings:
    penalty: int
    ramp: int
    palette: int
    snap: float
    tolerance: float


PRESETS = {
    "compact": Settings(90000,138000,136000,1.6,.64),
    "balanced": Settings(46000,85000,78000,.9,.47),
    "fine": Settings(18000,38000,28000,.58,.39),
}


def align(im):
    im=ImageOps.exif_transpose(im)
    if im.mode!="RGB":
        rgba=im.convert("RGBA")
        im=Image.new("RGB",rgba.size,"white")
        im.paste(rgba,mask=rgba.getchannel("A"))
    w,h=im.size
    shape=(max(1,round(N*w/max(w,h))),max(1,round(N*h/max(w,h))))
    x,y=((N-v)//2 for v in shape)
    out=Image.new("RGB",(N,N),"white")
    out.paste(im.resize(shape,Image.Resampling.LANCZOS),(x,y))
    return np.asarray(out), (x,y,x+shape[0],y+shape[1])


def measure(src,pred,box):
    x,y,u,v=box
    delta=src[y:v,x:u].astype(float)-pred[y:v,x:u]
    return dict(psnr=round(10*np.log10(255**2/max(1.e-10,(delta**2).mean())),4),
                mae=round(abs(delta).mean(),4),
                large=round((np.max(np.abs(delta),axis=2)>50).mean(),6))


def split_cells(m, labels):
    """Separate connected components with the same Paint; a Fill can own several."""
    nbr=m[2]
    i,j=np.nonzero((nbr>=0)&(labels[:,None]==labels[nbr]))
    adj=csr_matrix((np.ones(len(i),"u1"),(i,nbr[i,j])),(len(nbr),len(nbr)))
    n,cells=connected_components(adj,directed=False)
    cell_styles=np.empty(n,"i")
    cell_styles[cells]=labels
    return cells,cell_styles


def project(src, box, ink, preset="balanced", progress=None, *, config=None, debug=None):
    cfg=config or PRESETS[preset]
    start=perf_counter()
    times={}
    def note(tag):
        times[tag]=round(perf_counter()-start,3)
        if progress:
            progress(tag)
    note("graph")
    target=ink.underpaint(src,box)
    m=planar.mesh(ink.paths,target,box,runs=ink.runs)
    note("partition")
    labels,groups,_=planar.partition(m,target,box,cfg.penalty,
                           refine=lambda m,q: snap(m,q,cfg.snap))
    x,y,r,b=box
    def coordinates(idx):
        yy,xx=np.divmod(idx,r-x)
        return np.column_stack([xx+x+.5,yy+y+.5])
    sig=(m[4]*(1-ink.alpha))[y:b,x:r].ravel().astype(float)
    rgb=target[y:b,x:r].reshape(-1,3).astype(float)
    note("fit")
    raw=[paint.fit(coordinates(i),rgb[i],sig[i],cfg.ramp) for i in groups]
    labels,groups,raw,lights=shading.compress(m,labels,groups,raw,target,rgb,sig,coordinates,cfg)
    lookup,styles=paint.group(raw,np.array(list(map(len,groups))),cfg.palette,lights)
    style_id=lookup[labels]
    cells,cell_styles=split_cells(m,style_id)
    fills=paint.compose(m,style_id,cell_styles,styles)
    for i,items in lights.items():
        owned=np.flatnonzero(cell_styles==lookup[i]).tolist()
        for item in sorted(items,key=lambda item: item[-1]>=0):
            fills.append(shading.radial(item,owned))
    fills.sort(key=lambda f:("base","shadow","highlight").index(f["layer"]))
    note("paths")
    geo,stats=geometry(m,cells,len(cell_styles),box,cfg.tolerance)
    surface=src.astype(float)
    flat=np.zeros((len(rgb),3))
    for k,g in enumerate(groups):
        pts=coordinates(g)
        flat[g]=styles[lookup[k]].evaluate(pts)
        for item in sorted(lights.get(k,()),key=lambda item: item[-1]>=0):
            flat[g]=shading.apply(pts,flat[g],item)
    surface[y:b,x:r]=flat.reshape(b-y,r-x,3)
    feather=shading.feather(m,labels,raw,groups,lookup,(cells,cell_styles),target,sig,surface,box)
    note("ink")
    result=ink.tint(src,surface)
    obj=dict(version="brush-studio/1",size=N,box=list(box),stroke=ink.stroke,**geo,fills=fills,feather=feather)
    validate(obj,ink)
    note("done")
    if debug is not None:
        debug.update(target=target, surface=surface, result=result, times=times)
    metrics=dict(feather=len(feather),triangles=len(m[1]),regions=len(groups),cells=len(cell_styles),strokes=len(ink.paths),
        aux=len(geo["aux"])-1, guide_points=sum(len(a)//2 for a in geo["aux"][1:]),
        fills=len(fills),compound=sum(len(f["cells"])>1 for f in fills),
        **{k:sum(f["layer"]==k for f in fills) for k in ("base","shadow","highlight")},
        **{k:sum(f["kind"]==k for f in fills) for k in ("solid","linear","radial")},
        ink_length=round(stats["reused"],2),
        aux_length=round(stats["boundary"]-stats["reused"],2),
        reuse=round(stats["reused"]/max(1.e-10,stats["boundary"]),4),
        **measure(src,result,box),seconds=times["done"])
    return obj,metrics


def encode(obj):
    return json.dumps(obj,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()


def restore_image(src, box, key, path: Path, **kwargs):
    folder=path/key
    text=(folder/"ink.brush").read_text()
    ink=Ink.read(text,(folder/"ink.paint").read_bytes())
    return project(src,box,ink,**kwargs)
