"""StripMaker local and secondary classifiers and StrokeStrip centerline fit."""

import ctypes as ct
from functools import cache
from threading import Lock

import clarabel
import numpy as np
from scipy.sparse import csc_matrix
from brush_gauss import out

folder = out / "strips"
_native_lock = Lock()
Int = ct.c_int
Double = ct.c_double
PI = ct.POINTER(Int)
PD = ct.POINTER(Double)
Solver = ct.CFUNCTYPE(Int, Int, Int, Int, PI, PI, PD, PD, PI, PI, PD, PD, PD)


def array(p, n):
    return np.ctypeslib.as_array(p, shape=(n,))


def solve(n, m, fixed, cp, ix, v, q, ap, ai, av, b, x):
    def sparse(rows, pointers, indices, values):
        offsets = array(pointers, n + 1)
        count = offsets[-1]
        return csc_matrix(
            (array(values, count), array(indices, count), offsets), shape=(rows, n)
        )

    h = sparse(n, cp, ix, v)
    a = sparse(m, ap, ai, av)
    settings = clarabel.DefaultSettings()
    settings.verbose = False
    settings.max_threads = 1
    cones = [clarabel.ZeroConeT(fixed), clarabel.NonnegativeConeT(m - fixed)]
    res = clarabel.DefaultSolver(
        h, array(q, n), a, array(b, m), cones, settings
    ).solve()
    if res.status not in (
        clarabel.SolverStatus.Solved,
        clarabel.SolverStatus.AlmostSolved,
    ):
        return 0
    z = np.array(res.x)
    errors = a @ z - array(b, m)
    errors[:fixed] = np.abs(errors[:fixed])
    if not np.isfinite(z).all() or np.max(errors) > 1e-5:
        return 0
    array(x, n)[:] = z
    return 1


@cache
def native():
    lib = ct.CDLL(str(folder / "strip.so"))
    lib.compare_strips.argtypes = [Solver, Int, Int, PI, PI, PD, Double, Int, PD, PD]
    lib.compare_strips.restype = Int
    lib.reset_strips.argtypes = []
    lib.reset_strips.restype = None
    return lib


def pair(x, y, width=3.0):
    """Return local score (-1 if filtered), centerline and 27 features."""
    with _native_lock:
        return _compare([x, y], (0, 1), width, 0)


def secondary(lines, seeds, trials, width=3.0, *, strict=True):
    """Use disjoint local pairs as context for pairs and (pair, single) trials."""
    with _native_lock:
        native().reset_strips()
        try:
            used = set()
            for ids in seeds:
                if len(ids) != 2 or used.intersection(ids):
                    raise ValueError("Expected disjoint seed pairs")
                score, q, _ = _compare(lines, ids, width, 1)
                if score < 0.5 or not len(q):
                    if not strict:
                        # With full-page IDs an upstream local fit can disagree
                        # with the same pair tested as (0,1). It cannot be
                        # used as a reference example for the second stage.
                        continue
                    raise ValueError("Seed must be a positive local pair")
                used.update(ids)
            if not used:
                if not strict:
                    return []
                raise ValueError("Secondary classification requires local examples")
            return [_compare(lines, ids, width, 2) for ids in trials]
        finally:
            native().reset_strips()


def _compare(lines, ids, width, stage):
    if (
        len(ids) not in (2, 3)
        or len(set(ids)) != len(ids)
        or min(ids) < 0
        or max(ids) >= len(lines)
    ):
        raise ValueError("Expected two or three distinct line indices")
    inputs = [np.asarray(lines[i], dtype=np.float64) for i in ids]
    if not (
        np.isfinite(width)
        and width > 0
        and all(
            v.ndim == 2
            and v.shape[1] == 2
            and len(v) >= 2
            and np.isfinite(v).all()
            and np.all(np.diff(v, axis=0).any(axis=1))
            for v in inputs
        )
    ):
        raise ValueError("Expected open polylines and a positive normalization width")
    points = np.ascontiguousarray(np.vstack(inputs))
    ids = np.array(ids, dtype=np.int32)
    lengths = np.array(list(map(len, inputs)), dtype=np.int32)
    result = np.zeros(36)
    result[0] = -1
    q = np.empty((8192, 2))
    errors = []

    @Solver
    def callback(*args):
        try:
            return solve(*args)
        except Exception as e:
            errors.append(e)
            return 0

    n = native().compare_strips(
        callback,
        stage,
        len(ids),
        ids.ctypes.data_as(PI),
        lengths.ctypes.data_as(PI),
        points.ctypes.data_as(PD),
        width,
        len(q),
        q.ctypes.data_as(PD),
        result.ctypes.data_as(PD),
    )
    if errors:
        raise errors[0]
    if n < 0:
        raise RuntimeError(f"StripMaker native fit failed ({n})")
    return result[0], q[:n].copy(), result[3 : 3 + int(result[2])]
