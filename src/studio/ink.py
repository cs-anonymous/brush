"""Register B6A + BGa2 and fit only the colour of the frozen strokes."""

from dataclasses import dataclass
import base64
import sys

import cv2
import numpy as np
from scipy.interpolate import PchipInterpolator, CubicSpline

from . import ROOT
from .native import library, planar

sys.path.insert(0, str(ROOT / "src/extract"))
from brush_structure import pack, unpack  # noqa: E402
from brush_gauss import b3, b6, scale  # noqa: E402

N = planar.N


def color(c):
    return "#" + np.clip(np.rint(c), 0, 255).astype("u1").tobytes().hex()


def basis(t, n):
    """Linear interpolation of n uniformly spaced stops."""
    if n == 1:
        return np.ones((len(t), 1))
    z = np.clip(t, 0, 1).astype(float) * (n-1)
    return np.maximum(0, 1 - np.abs(z[:, None]-np.arange(n)))


def sample(path, cuts):
    xy, t, radius, alpha, core = path
    xy, radius = xy / scale, radius / scale
    d = b3.arclength(xy)
    steps = np.maximum(3, np.ceil(np.linalg.norm(np.diff(xy, axis=0),axis=1) / .7)).astype(int)
    at = np.r_[0, steps.cumsum()]
    if len(d) > 1:
        positions = np.interp(np.arange(at[-1]+1), at, d)
        curve = CubicSpline(d, xy, bc_type="natural")(positions)
    else:
        curve = xy.copy()
    arc = b3.arclength(curve)
    u = arc/max(1.e-9, arc[-1])
    r = PchipInterpolator(t, radius)(u) if len(t)>1 else np.full(len(u), radius[0])
    a = np.interp(u, t, alpha)
    runs = []
    start = 0
    for j in sorted(cuts):
        runs.append([start, at[j]])
        start = at[j+1]
    runs.append([start, len(u)-1])
    return np.column_stack([curve,r,a,u]), np.array(runs,"i"), core, arc[-1]


@dataclass
class Ink:
    stroke: dict
    paths: list
    runs: list
    hits: list
    alpha: np.ndarray

    @classmethod
    def read(cls, text: str, paint: bytes):
        paths, cuts = unpack(text, paint)
        if (pack(paths,cuts) if paths else blank()) != (text,paint):
            raise ValueError("B6A / BGa2 round trip failed")
        points, runs, hits = [], [], []
        mask = np.zeros(N*N, "f")
        arc = np.empty_like(mask)
        opacity = np.zeros_like(mask)
        ids = np.empty(N*N, "i")
        fn = library().coverage
        for path, hidden in zip(paths, cuts, strict=True):
            p, run, core, length = sample(path, hidden)
            n = fn(N,p.ctypes.data,len(p)-1,core,len(run),run.ctypes.data,
                   mask.ctypes.data,arc.ctypes.data,ids.ctypes.data)
            k = ids[:n].copy()
            opacity[k] += (1-opacity[k])*mask[k]
            points.append(p[:,:2])
            hits.append((k, mask[k], arc[k], length))
            mask[k] = 0
            runs.append(run)
        stroke = dict(b6a=text, paint=base64.b64encode(paint).decode("ascii"))
        return cls(stroke, points,runs,hits, opacity.reshape(N,N))

    def underpaint(self, source, box):
        """Remove only narrow ink valleys with actual stroke support."""
        gray = cv2.cvtColor(source,cv2.COLOR_RGB2GRAY)
        valley = cv2.morphologyEx(gray,cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(7,7))) - gray
        mask = ((self.alpha>.14) & (valley>9)).astype("u1")
        x,y,u,v=box
        restored = source.copy()
        roi = np.s_[y:v,x:u]
        if mask[roi].any():
            restored[roi] = cv2.inpaint(source[roi],mask[roi],3,cv2.INPAINT_NS)
        return restored

    def tint(self, source, surface):
        """Regularized source-over regression, without touching ink paths or BGa2."""
        colors = []
        target = source.reshape(-1,3).astype(float)
        result = surface.reshape(-1,3).astype(float)
        for k, a, u, length in self.hits:
            if not len(k):
                colors.append(["#000000ff"])
                continue
            bottom = result[k]
            y = target[k] - bottom
            # Optimise a single colour opacity multiplier per stroke. Reject
            # extra colour knots when they cannot repay their description cost.
            best = float("inf")
            winner = None
            for n in sorted({1, min(7, int(length/34)+2)}):
                B = basis(u,n)
                X = B*a[:,None]
                gram = X.T@X
                L = np.diff(np.eye(n),axis=0)
                # Ridge towards observed colours for poorly supported knots.
                prior = (X.T@target[k]) / np.maximum(X.sum(0)[:,None],1.e-6)
                solve = np.linalg.solve(gram+0.12*np.eye(n)+0.45*L.T@L,
                    np.column_stack([X.T@y, X.T@(a[:,None]*bottom)+.12*prior]))
                for strength in (1.,.72,.46,.25,.1):
                    c = np.rint(np.clip(solve[:,:3]/strength+solve[:,3:],0,255))
                    pred = bottom + (a[:,None]*strength)*(B@c-bottom)
                    err = np.sum((pred-target[k])**2) + (n-1)*2700 + 8*len(k)*(1-strength)**2
                    if err < best:
                        best = err
                        result[k] = pred
                        winner = [color(np.r_[row,255*strength]) for row in c]
            colors.append(winner)
        self.stroke["colors"] = colors
        return result.reshape(source.shape)


def blank():
    return b6.header(26).replace("!!B6", "!!B6A"), b"BGa2\0\0"
