"""Reduce the common subdivision to once-stored ink and transparent strokes."""

from collections import defaultdict
from itertools import combinations

import numpy as np

from .native import library, planar

RES = 100_000_000
GRID = planar.grid


def snap(m, labels, force):
    """Prefer existing ink, paying for displacement by triangle area and local contrast."""
    nodes, tri, nbr, ink = m[:4]
    vertices = nodes[tri]
    edges = np.roll(vertices, 1, axis=1) - np.roll(vertices, -1, axis=1)
    lengths = np.linalg.norm(edges, axis=2)
    a, b, c = vertices.transpose(1, 0, 2)
    area = 0.5 * np.abs(
        (b[:, 0]-a[:, 0])*(c[:, 1]-a[:, 1])-(b[:, 1]-a[:, 1])*(c[:, 0]-a[:, 0])
    )
    _, ids = np.unique(labels,return_inverse=True)
    ids = np.ascontiguousarray(ids.ravel(),dtype='i')
    sizes = np.bincount(ids, weights=area)
    xy = vertices.mean(1).astype(int).clip(0,planar.N-1)
    confidence = m[4][xy[:,1],xy[:,0]]
    fidelity = area*(.55+.55*confidence)*(1+np.minimum(4,40/np.maximum(sizes[ids],1)))/force
    lengths[ink>0]*=.015
    library().snap(len(tri),len(sizes),*(a.ctypes.data for a in (nbr,lengths,fidelity,ids)))
    return ids


def _join_guides(nodes, edges, box):
    """Pair similar tangents at junctions. Never invent a connector between endpoints."""
    x,y,w,h = [v*GRID for v in box]
    frame = []
    guides = {}
    incidents = defaultdict(list)
    for j,e in enumerate(edges):
        if len(e)==5:
            continue
        a,b=nodes[e[0]],nodes[e[1]]
        line = [*a, *(e[2] if len(e)==3 else []), *b]
        same_x = a[0]==b[0] and a[0] in (x,w) and all(t==a[0] for t in line[::2])
        same_y = a[1]==b[1] and a[1] in (y,h) and all(t==a[1] for t in line[1::2])
        if same_x or same_y:
            frame.append(j)
            continue
        p=np.array(line).reshape(-1,2)
        guides[j]=p
        for side,q in enumerate((p,p[::-1])):
            d=q[min(3,len(q)-1)]-q[0]
            if len(q)<=4 and np.all(d==0):
                d=q[1]-q[0]
            incidents[e[side]].append((2*j+side,d/max(1,np.linalg.norm(d))))
    # The canvas boundary is a single transparent, closed stroke.
    def position(i):
        a,b = nodes[i]
        if b==y:
            return a-x
        if a==w:
            return w-x+b-y
        if b==h:
            return w-x+h-y+w-a
        return 2*(w-x)+h-y+h-b

    border=sorted({i for j in frame for i in edges[j][:2]},key=position)
    lookup = {i:k for k,i in enumerate(border)}
    aux=[[z for i in border+border[:1] for z in nodes[i]]]
    for j in frame:
        a,b=edges[j][:2]
        s,t=lookup[a],lookup[b]
        if abs(s-t)>1:
            if s==0:
                s=len(border)
            else:
                t=len(border)
        assert abs(s-t)==1
        edges[j]=[a,b,-1,s,t]

    pairs={}
    for options in incidents.values():
        candidates=[]
        for (a,u),(b,v) in combinations(options,2):
            if a//2!=b//2 and u@v < -.65:
                candidates.append((u@v,a,b))
        for _,a,b in sorted(candidates):
            if a not in pairs and b not in pairs:
                pairs[a]=b
                pairs[b]=a

    ends=[2*j+i for j in guides for i in (0,1)]
    for end in sorted(ends,key=pairs.__contains__):
        if end//2 not in guides:
            continue
        points=[]
        while end//2 in guides:
            j,rev=divmod(end,2)
            p = guides.pop(j)[:: -1 if rev else 1]
            if not points:
                points.append(p[0].tolist())
            assert points[-1]==p[0].tolist()
            s=len(points)-1
            points.extend(p[1:].tolist())
            t=len(points)-1
            edges[j]=[*edges[j][:2],-len(aux)-1,*( (t,s) if rev else (s,t) )]
            if end^1 not in pairs:
                break
            end=pairs[end^1]
        aux.append([z for v in points for z in v])
    assert not guides
    return aux


def geometry(m, labels, count, box, tolerance):
    nodes,edges,cells,stats=planar.contours(m,labels,count,tolerance=tolerance,resolution=RES)
    aux=_join_guides(nodes,edges,box)
    return dict(grid=GRID,arc=RES,nodes=nodes,edges=edges,cells=cells,aux=aux),stats


def validate(obj, ink):
    """Check geometry and incidence, including the gaps in hidden ink."""
    nodes,edges,cells = obj["nodes"],obj["edges"],obj["cells"]
    assert len(ink.paths)==len(obj["stroke"]["colors"])
    base=[]
    for fill in obj["fills"]:
        ids=fill["cells"]
        assert ids and len(ids)==len(set(ids)) and min(ids)>=0 and max(ids)<len(cells)
        if fill["layer"]=="base":
            base.extend(ids)
        assert not set(fill).intersection({"path","polygon","points","image"})
    assert sorted(base)==list(range(len(cells)))
    usage = defaultdict(list)
    for face in cells:
        assert face
        for ring in face:
            assert ring
            for a,b in zip(ring,ring[1:]+ring[:1]):
                assert 0<abs(a)<=len(edges)
                assert edges[abs(a)-1][int(a>0)]==edges[abs(b)-1][int(b<0)]
                usage[abs(a)-1].append(a)
    arcs=[]
    for p in ink.paths:
        d=np.r_[0,np.cumsum(np.linalg.norm(np.diff(p,axis=0),axis=1))]
        arcs.append(d/max(d[-1],1.e-10))
    guides = [np.asarray(line).reshape(-1,2) for line in obj["aux"]]
    visits=[np.zeros(len(line)-1,"i") for line in guides]
    for j,(a,b,k,s,t) in enumerate(edges):
        assert s!=t
        ends = np.array([nodes[a],nodes[b]])
        if k>=0:
            assert max(s,t)<=RES and min(s,t)>=0
            d=arcs[k]
            lo,hi=np.sort([s/RES,t/RES])
            # Segment intersections are snapped to the 0.001 px arrangement grid.
            err=.003/max(1,ink.hits[k][-1])
            assert any(d[u]-err<=lo and d[v]+err>=hi for u,v in ink.runs[k])
            test=np.column_stack([np.interp([s/RES,t/RES],d,c) for c in ink.paths[k].T])
            assert np.max(np.abs(test-ends/GRID))<.004
        else:
            line=guides[-k-1]
            assert 0<=min(s,t)<max(s,t)<len(line)
            assert np.array_equal(line[[s,t]],ends)
            visits[-k-1][min(s,t):max(s,t)]+=1
        if k==-1:
            assert len(usage[j])==1
        else:
            assert len(usage[j])==2 and sum(usage[j])==0
    assert all(np.all(v==1) for v in visits)
