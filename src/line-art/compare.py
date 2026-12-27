"""Compare raw line maps. See README.md for the two controlnet-aux modules."""

import functools
import hashlib
import sys
from pathlib import Path

from skimage import data
from clip_brush import project

import numpy as np
import torch
from PIL import Image, ImageOps
from torch import nn

from detector_fine import Generator
from detector_anime import UnetGenerator

weights, inputs, out = map(Path, sys.argv[1:])
out.mkdir(exist_ok=True, parents=True)
device = "cuda" if torch.cuda.is_available() else "cpu"
torch.backends.cudnn.deterministic = True


def load(net, name, digest):
    path = weights / name
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Unexpected checkpoint: {path}")
    state = torch.load(path, map_location="cpu", weights_only=True)
    net.load_state_dict({k.removeprefix("module."): v for k, v in state.items()})
    return net.eval().to(device)


norm = functools.partial(nn.InstanceNorm2d, affine=False, track_running_stats=False)
anime = load(
    UnetGenerator(3, 1, 8, 64, norm_layer=norm, use_dropout=False),
    "netG.pth",
    "ccabdcc3f5cf3c07cf65d58776acb21df7dfda825cdc70c9766a93fd62bfc488",
)
fine = load(
    Generator(3, 1, 3),
    "sk_model.pth",
    "c686ced2a666b4850b4bb6ccf0748031c3eda9f822de73a34b8979970d90f0c6",
)


def samples():
    db, _ = project(Path(__file__).resolve().parents[1] / "yaemiko_haihu.zip")
    import io

    preview = db.execute("select ImageData from CanvasPreview limit 1").fetchone()[0]
    yield "yae", Image.open(io.BytesIO(preview))
    yield "photo", Image.fromarray(data.astronaut())
    for key in (8676015, 9775430, 9344357, 12595683, 12399251, 8653296):
        path = inputs / f"{key}.jpg"
        if path.exists():
            yield str(key), Image.open(path)


with torch.inference_mode():
    for key, original in samples():
        im = original.convert("RGBA")
        rgb = Image.new("RGB", im.size, "white")
        rgb.paste(im, mask=im.getchannel("A"))
        padded = ImageOps.pad(
            rgb, (1024, 1024), color="white", method=Image.Resampling.LANCZOS
        )
        x = torch.tensor(np.array(padded), device=device).float().permute(2, 0, 1)[None]
        side = Image.new("RGB", (3072, 1024), "white")
        side.paste(padded)
        for j, y in enumerate(
            [anime(x / 127.5 - 1) * 127.5 + 127.5, fine(x / 255) * 255], 1
        ):
            line = Image.fromarray(y[0, 0].clamp(0, 255).byte().cpu().numpy())
            line.save(out / f"{key}-{j}.png")
            side.paste(line, (j * 1024, 0))
        side.save(out / f"{key}.png")
