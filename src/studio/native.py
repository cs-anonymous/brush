"""Build the small shared library atomically, including the gallery's mesh solver."""

import ctypes as ct
from functools import cache
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from . import BUILD, ROOT

GALLERY = ROOT / "src/brush-gallery"
sys.path.insert(0, str(GALLERY))
import planar  # noqa: E402


@cache
def library():
    sources = [GALLERY / name for name in ("region_fit.cpp", "snap.cpp")]
    sources.append(Path(__file__).with_name("coating.cpp"))
    fingerprint = hashlib.sha256(b"".join(p.read_bytes() for p in sources)).hexdigest()[:12]
    BUILD.mkdir(parents=True, exist_ok=True)
    target = BUILD / ("engine-" + fingerprint + ".so")
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=BUILD) as tmp:
            dst = Path(tmp) / "engine.so"
            subprocess.run(
                [os.environ.get("CXX", "g++"), "-O3", "-std=c++17", "-fPIC", "-shared",
                 *sources, "-o", dst], check=True,
            )
            dst.replace(target)
    planar.lib = target
    result = ct.CDLL(str(target))
    i, ptr = ct.c_int, ct.c_void_p
    result.coverage.argtypes = [i, ptr, i, ct.c_double, i, ptr, ptr, ptr, ptr]
    result.coverage.restype = i
    result.snap.argtypes = [i, i, ptr, ptr, ptr, ptr]
    result.snap.restype = None
    return result


if __name__ == "__main__":
    library()
