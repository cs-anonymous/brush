"""Joint estimation of paint, material groups and light from a single view."""

from dataclasses import dataclass
import numpy as np
from scipy.spatial import cKDTree

from .ink import basis, color

LUMA = np.array([.299, .587, .114])


@dataclass
class Paint:
    mean: np.ndarray
    stops: np.ndarray
    axis: tuple = ()
    kind: str = "solid"

    def evaluate(self, xy):
        if not self.axis:
            return self.stops[0]
        if self.kind=="linear":
            a,b=np.array(self.axis).reshape(2,2)
            d=b-a
            t=((xy-a)@d)/(d@d)
        else:
            x,y,rx,ry,angle=self.axis
            u,v=(xy-[x,y]).T
            c,s=np.cos(angle),np.sin(angle)
            t=np.hypot((u*c+v*s)/rx,(-u*s+v*c)/ry)
        return basis(t,len(self.stops))@self.stops

    def record(self, cells, layer="base", base=None):
        colors=self.stops
        if base is not None:
            # Smallest common alpha which keeps all stops in the RGB cube,
            # with a little slack to avoid amplifying near-flat noise.
            delta=colors-base
            limit=np.max(np.where(delta<0,-delta/np.maximum(1,base),delta/np.maximum(1,255-base)))
            alpha=round(255*min(1,max(.12,limit+.065)))
            colors = np.column_stack([base+delta*(255/alpha),np.full(len(delta),alpha)])
        p=dict(layer=layer,cells=cells,kind=self.kind,colors=[color(c) for c in colors])
        if self.axis:
            p["axis"]=list(self.axis)
        return p


def ramps(xy, rgb, w, mean):
    """Rank-one RGB regression plus a second-order estimate of elliptical isophotes."""
    mid=w@xy/w.sum()
    X=xy-mid
    Y=rgb-mean
    gram=X.T@(X*w[:,None])
    cross=X.T@(Y*w[:,None])
    chol=np.linalg.cholesky(gram+np.eye(2)*.01*w.sum())
    a=np.linalg.solve(chol,cross)
    drive=np.linalg.eigh(a@a.T)[1][:,-1]
    main=np.linalg.solve(chol.T,drive)
    main/=np.linalg.norm(main)
    t=X@main
    if np.ptp(t)>=3:
        limits=np.quantile(t,[0,.045,.955,1])
        for l,r in [limits[[0,3]],limits[[1,2]]]:
            if r-l>=3:
                yield "linear",tuple(np.round(np.r_[mid+l*main,mid+r*main],2)),(t-l)/(r-l)
    if len(w)<100 or np.ptp(xy,axis=0).min()<5:
        return
    # Project changes in colour onto their strongest direction, then use
    # the extremum and eigenvectors of a quadratic to locate a glow.
    z=Y@np.linalg.eigh(Y.T@(w[:,None]*Y))[1][:,-1]
    u,v=X.T
    design=np.column_stack([u*u,2*u*v,v*v,u,v,np.ones(len(w))])
    q=np.linalg.solve(design.T@(w[:,None]*design)+np.eye(6)*.001,design.T@(z*w))
    H=np.array([[q[0],q[1]],[q[1],q[2]]])
    if np.linalg.det(H)>1.e-14:
        centre=-.5*np.linalg.solve(H,q[3:5])
        if np.linalg.norm(centre)<1.6*np.linalg.norm(np.ptp(X,axis=0)):
            vals,vec=np.linalg.eigh(H)
            ratio=np.sqrt(abs(vals)).clip(1.e-8)
            ratio=np.clip(ratio/ratio[0],.12,8)
            R=(X-centre)@vec
            r=np.quantile(np.linalg.norm(R*ratio,axis=1),.99)/ratio
            if r.min()>2.5:
                axis=(*np.round(mid+centre,2),*np.round(r,2),round(np.arctan2(vec[1,0],vec[0,0]),5))
                yield "radial",axis,np.linalg.norm(R/r,axis=1)
    # Off-centre illumination: include an internal extremum when the
    # large flat background made the unconstrained Hessian indefinite.
    diff=abs(z)
    thick=w*(diff-diff.mean()).clip(0)**2
    if thick.sum()>1:
        pt=thick@xy/thick.sum()
        U=xy-pt
        v,vec=np.linalg.eigh(U.T@(thick[:,None]*U)/thick.sum())
        radii=np.sqrt(v.clip(1))*3
        axis=(*np.round(pt,2),*np.round(radii,2),round(np.arctan2(vec[1,0],vec[0,0]),5))
        yield "radial",axis,np.linalg.norm((U@vec)/radii,axis=1)


def fit(xy, rgb, confidence, cost):
    n=len(rgb)
    if n>3500:
        idx=np.linspace(0,n-1,3500).astype(int)
        xy,rgb,confidence=xy[idx],rgb[idx],confidence[idx]
    w=.18+.82*confidence
    mean=w@rgb/w.sum()
    # Give the interior more influence than the anti-aliased perimeter.
    diff=np.sum((rgb-mean)**2,axis=1)
    w=w/np.sqrt(1+diff/(3100+np.mean(diff)))
    w*=n/w.sum()
    mean=w@rgb/n
    result=Paint(mean,np.rint(mean[None]))
    best=w@np.sum((rgb-mean)**2,axis=1)
    if n<36 or best<max(cost,16*n):
        return result
    for kind,axis,t in ramps(xy,rgb,w,mean):
        for k in ([2,3,5] if n>175 else [2]):
            B=basis(t,k)
            prior=.4*n/len(w)
            X=B.T*w
            stops=np.linalg.solve(X@B+np.eye(k)*prior,X@rgb+mean*prior)
            stops=np.rint(stops.clip(0,255))
            e=w@np.sum((rgb-B@stops)**2,axis=1)
            score=e+max(cost,16*n)*(1+.25*(k-2)+.18*(kind=="radial"))
            if score<best:
                result=Paint(mean,stops,axis,kind)
                best=score
    return result


def palette(colors,area,cost):
    """Quantize solids by weighted error, protecting large regions and rare, saturated accents."""
    if len(area)<2:
        return np.zeros(len(area),int)
    # Farthest insertion from the current palette. Reuse a swatch only
    # if moving the entire region would be cheaper than a new paint.
    weights=area.clip(8,1800)
    nearest=np.full(len(area),np.inf)
    i=area.argmax()
    centres=[]
    while True:
        centres.append(colors[i])
        nearest=np.minimum(nearest,np.sum((colors-colors[i])**2,axis=1))
        i=(nearest*weights).argmax()
        if nearest[i]*weights[i]<cost or len(centres)>=224:
            break
    centres=np.array(centres)
    for _ in range(5):
        ids=cKDTree(centres).query(colors)[1]
        _,ids=np.unique(ids,return_inverse=True)
        centres=np.column_stack([np.bincount(ids,weights=w*weights) for w in colors.T])/np.bincount(ids,weights=weights)[:,None]
    return ids


def group(styles,areas,cost,protected=()):
    solid=np.array([i for i,p in enumerate(styles) if p.kind=="solid" and i not in protected],int)
    if not len(solid):
        return np.arange(len(styles)),styles
    colors=np.array([styles[i].mean for i in solid])
    labels=palette(colors,areas[solid],cost)
    masks=np.arange(len(styles))+len(styles)
    masks[solid]=labels
    weights=np.bincount(masks,weights=areas)
    order=np.argsort(-weights,kind="stable")[:len(np.unique(masks))]
    result=[]
    for k in order:
        if k>=len(styles):
            result.append(styles[k-len(styles)])
            continue
        ix=np.flatnonzero(labels==k)
        mean=np.average(colors[ix],weights=areas[solid[ix]],axis=0)
        result.append(Paint(mean,np.rint(mean[None])))
    dest=np.empty(len(weights),int)
    dest[order]=np.arange(len(order))
    return dest[masks],result


def materials(m,labels,styles):
    """Pick an adjacent larger swatch under compatible shadow or specular regions."""
    nodes,tri,nbr,ink=m[:4]
    i,j=np.nonzero((nbr>=0)&(labels[:,None]!=labels[nbr]))
    length=np.linalg.norm(nodes[tri[i,(j+1)%3]]-nodes[tri[i,(j+2)%3]],axis=1)
    contact=np.zeros((len(styles),len(styles)))
    np.add.at(contact,(labels[i],labels[nbr[i,j]]),length*np.where(ink[i,j],.12,1))
    colors=np.array([p.mean for p in styles])
    y=colors@LUMA
    chroma=colors-y[:,None]
    parent=np.arange(len(styles))
    for i in range(1,len(styles)):
        # A dark tint and a white reflection retain a fraction of the
        # carrier's chroma. Resist independent edges marked by ink.
        candidates=np.flatnonzero((contact[i,:i]>1.4)&(parent[:i]==np.arange(i)))
        if not len(candidates):
            continue
        d=y[i]-y[candidates]
        ratio=np.where(d>0,(255-y[i])/np.maximum(1,255-y[candidates]),y[i]/np.maximum(1,y[candidates]))
        predict=chroma[candidates]*(.30+.70*ratio[:,None])
        mismatch=np.linalg.norm(predict-chroma[i],axis=1)
        support=contact[i,candidates]/max(1,contact[i].sum())
        score=mismatch+abs(d)*.24-22*np.sqrt(support)
        score[(abs(d)<7)|(abs(d)>130)]=np.inf
        score[[bool(styles[j].axis) for j in candidates]]=np.inf
        winner=score.argmin()
        if score[winner]<25:
            parent[i]=candidates[winner]
    return parent


def compose(m,labels,cell_styles,styles):
    parent=materials(m,labels,styles)
    layers={"base":[],"shadow":[], "highlight":[]}
    for i,p in enumerate(styles):
        k=parent[i]
        if i==k:
            cells=np.flatnonzero(parent[cell_styles]==i).tolist()
            layers["base"].append(p.record(cells))
        else:
            base=styles[k].stops[0]
            layer="shadow" if (p.mean-base)@LUMA<0 else "highlight"
            layers[layer].append(p.record(np.flatnonzero(cell_styles==i).tolist(),layer,base))
    return [obj for rows in layers.values() for obj in rows]
