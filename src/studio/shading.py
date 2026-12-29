"""Smooth light over a common material without cutting a new boundary."""

import numpy as np
import cv2

from .paint import fit, LUMA
from .ink import color


def soft_groups(m, labels, target, means, areas, blend=False):
    """Propose joining ramps only where the source supports a soft transition."""
    nodes,tri,nbr,ink=m[:4]
    i,j=np.nonzero((nbr>np.arange(len(tri))[:,None])&(labels[:,None]!=labels[nbr]))
    if not len(i):
        return []
    a,b=nodes[tri[i,(j+1)%3]],nodes[tri[i,(j+2)%3]]
    length=np.linalg.norm(a-b,axis=1)
    u,v=((a+b)*.5).astype(int).clip(0,len(target)-1).T
    blur=cv2.GaussianBlur(target.astype("f"),(7,7),1.12)
    mag=np.sqrt(sum((cv2.Sobel(blur,-1,*t,scale=.125)**2).mean(axis=2)
                    for t in [(1,0),(0,1)]))
    gentle=(mag[v,u]<7.0)&(ink[i,j]==0)
    endpoints=np.sort(np.column_stack([labels[i],labels[nbr[i,j]]]),axis=1)
    pairs,which=np.unique(endpoints,axis=0,return_inverse=True)
    total=np.bincount(which,weights=length)
    soft=np.bincount(which,weights=length*gentle)/total
    dif=np.linalg.norm(means[pairs[:,0]]-means[pairs[:,1]],axis=1)
    use=(total>3.8)&(soft>.70)&(dif<66)
    if blend:
        use=(total>3.2)&(soft>.34)&(dif<88)
    sets={j:{j} for j in range(len(areas))}
    ids=np.arange(len(areas))
    for e in np.argsort(dif+28*(1-soft)-np.log1p(total)*3):
        if not use[e]:
            continue
        l,r=ids[pairs[e]]
        if l==r:continue
        merged=sets[l]|sets[r]
        if len(merged)>(32 if blend else 14) or np.linalg.norm(np.ptp(means[sorted(merged)],axis=0))>(148 if blend else 96):continue
        ids[list(sets[r])]=l
        sets[l]=merged
        del sets[r]
    return [sorted(g) for g in sets.values() if len(g)>1]


def spot(t):
    # A radial gradient with five equally spaced alpha stops.
    return np.interp(t, [0,.25,.5,.75,1],[1,.84,.45,.12,0])


def ellipse(xy,axis):
    x,y,rx,ry,ang=axis
    c,s=np.cos(ang),np.sin(ang)
    u,v=(xy-[x,y]).T
    return spot(np.hypot((u*c+v*s)/rx,(v*c-u*s)/ry))


def patch(xy, target, base, weight, cost):
    """Find a concentrated residual, fit ellipse candidates and invert source-over."""
    err=target-base
    energy=weight*np.sum(err*err,axis=1)
    if energy.sum()<cost:
        return
    lo=xy.min(0)
    step=max(3,int(np.sqrt(len(xy))*.16))
    cells=((xy-lo)//step).astype(int)
    keys=cells[:,0]*(cells[:,1].max()+1)+cells[:,1]
    w=np.bincount(keys,weights=weight)
    total=np.column_stack([np.bincount(keys,weights=weight*c) for c in err.T])
    centre=(np.sum(total**2,axis=1)/(w+2)).argmax()
    direction=total[centre]/max(.01,np.linalg.norm(total[centre]))
    dots=err@direction
    seed=np.average(xy[keys==centre],axis=0,weights=weight[keys==centre])
    mass=weight*dots.clip(0,65)**2
    if mass.sum()<.01:return
    best=cost
    result=None
    dist=np.sum((xy-seed)**2,axis=1)
    radius=np.clip(np.sqrt(weight.sum()),14,100)
    for sigma in [radius*.28, radius*.74, radius*2.1]:
        q=mass/(1+dist/(sigma*sigma))**2
        point=q@xy/q.sum()
        X=xy-point
        vals,vec=np.linalg.eigh(X.T@(q[:,None]*X)/q.sum())
        R=X@vec
        widths=np.sqrt(vals.clip(3))
        angle=round(np.arctan2(vec[1,0],vec[0,0]),5)
        for scale in [2.2,3.8,5.6]:
            radii=widths*scale
            h=spot(np.linalg.norm(R/radii,axis=1))
            v=weight*h
            den=v@h
            if den<2:continue
            carrier=(v*h)@base/den
            change=v@err/den
            amin=np.max(np.where(change<0,-change/np.maximum(1,carrier),change/np.maximum(1,255-carrier)))
            opacity=round(255*min(.91,max(.055,amin+.04)))/255
            tint=np.rint((carrier+change/opacity).clip(0,255))
            diff=(tint-base)*h[:,None]*opacity
            gain=weight@np.sum((2*err-diff)*diff,axis=1)
            if gain>best:
                best=gain
                axis=[*point.round(2),*radii.round(2),angle]
                result=axis,tint,opacity,change@LUMA
    return result


def apply(xy,base,item):
    axis,tint,opacity,_=item
    return base+(tint-base)*(opacity*ellipse(xy,axis))[:,None]


def radial(item,cells):
    axis,tint,opacity,direction=item
    return dict(kind="radial",axis=axis,colors=[color(np.r_[tint,255*opacity*a]) for a in spot(np.linspace(0,1,5))],
                cells=cells,layer="shadow" if direction<0 else "highlight")


def compress(m,labels,groups,raw,target,rgb,sig,xy,cfg):
    """Test replacement of a chain of separate bands by one continuous paint."""
    areas=np.array(list(map(len,groups)))
    means=np.array([p.mean for p in raw])
    candidates=soft_groups(m,labels,target,means,areas)
    changed={}
    skip=set()
    for ids in candidates:
        idx=np.concatenate([groups[i] for i in ids])
        if len(idx)<90: continue
        pts=xy(idx)
        c=rgb[idx]
        w=.3+.7*sig[idx]
        before=np.vstack([np.broadcast_to(raw[i].evaluate(xy(groups[i])),(len(groups[i]),3)) for i in ids])
        loss=w@np.sum((c-before)**2,axis=1)
        fee=cfg.penalty*.62
        model=fit(pts,c,sig[idx],cfg.ramp)
        after=np.broadcast_to(model.evaluate(pts),c.shape)
        spots=[]
        prev=loss+fee*(len(ids)-1)+.28*cfg.ramp*(sum(bool(raw[i].axis) for i in ids)-bool(model.axis))
        stride=max(1,(len(c)+3500)//3500)
        for _ in range(min(len(ids)-1,5)):
            item=patch(pts[::stride],c[::stride],after[::stride],w[::stride]*stride,cfg.ramp*.70)
            if item is None: break
            after=apply(pts,after,item)
            spots.append(item)
        if w@np.sum((c-after)**2,axis=1)+.48*cfg.ramp*len(spots) < prev:
            changed[ids[0]]=(ids,idx,model,spots)
            skip.update(ids[1:])
    lookup=np.empty(len(groups),"i")
    regions=[]
    paints=[]
    lights={}
    for i,g in enumerate(groups):
        if i in skip:continue
        ids,idx,p,spots=changed.get(i,([i],g,raw[i],[]))
        j=len(regions)
        lookup[ids]=j
        if spots:lights[j]=spots
        regions.append(idx)
        paints.append(p)
    return lookup[labels],regions,paints,lights


def feather(m,labels,raw,groups,lookup,cell_styles,target,sig,surface,box):
    """Soften only selected joins. The entire support is always a union of cells."""
    x,y,u,v=box
    means=np.array([q.mean for q in raw])
    candidates=soft_groups(m,labels,target,means,list(map(len,groups)),blend=True)
    # A palette entry may serve unrelated distant faces. Resolve the
    # actual per-triangle cell ID here instead of selecting by colour.
    cells,style_ids=cell_styles
    regions=np.unique(np.stack((labels,cells),axis=1),axis=0)
    owner=[[] for _ in groups]
    for i,c in regions:owner[i].append(int(c))
    selected=[]
    for ids in candidates:
        cell_ids=sorted({c for i in ids for c in owner[i]})
        if len(cell_ids)<2 or len(cell_ids)>80:continue
        if any(lookup[i]!=style_ids[c] for i in ids for c in owner[i]):continue
        ii=np.concatenate([groups[i] for i in ids])
        if len(ii)<220:continue
        yy,xx=np.divmod(ii,u-x)
        yy+=y
        xx+=x
        gy,gx=int(yy.min()),int(xx.min())
        shape=(int(yy.max())-gy+1,int(xx.max())-gx+1)
        if len(ii)<shape[0]*shape[1]*.025:continue
        key=(yy-gy,xx-gx)
        mask=np.zeros((*shape,4),'f')
        old=surface[yy,xx]
        mask[key]=np.column_stack([old,np.ones(len(ii))])
        def loss(c):
            delta=np.minimum(80,abs(c-target[yy,xx]))
            return (np.sum(delta*(delta+5),axis=1)*(.2+.8*sig[ii])).sum()
        best=loss(old)-max(6500,2.2*len(ii))
        winner=None
        for sigma in (2.2,6.,13.):
            if min(shape)<sigma:break
            # Three normalized box passes approximate a Gaussian kernel.
            z=mask
            for factor in (1.8,2.,2.2):
                width=int(.5*sigma*factor)*2+1
                z=cv2.blur(z,(width,width),borderType=cv2.BORDER_CONSTANT)
            values=z[key]
            candidate=values[:,:3]/np.maximum(.00001,values[:,3:])
            e=loss(candidate)
            if e<best:
                best=e
                winner=(sigma,candidate)
        if winner is not None:
            sigma,candidate=winner
            surface[yy,xx]=candidate
            selected.append((len(ii),sigma,cell_ids))
    return [[sigma,ids] for _,sigma,ids in sorted(selected,reverse=True)]
