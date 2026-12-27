"""Lineart Fine with the same preprocessing as line-art/compare.py."""

from collect import out
import sys
import hashlib
import torch
import numpy as np
from PIL import Image, ImageOps

cache = out.parent / "line-art-models"
sys.path.insert(0, str(cache))
from detector_fine import Generator  # noqa: E402

device = "cuda" if torch.cuda.is_available() else "cpu"
weights = cache / "sk_model.pth"
assert (
    hashlib.sha256(weights.read_bytes()).hexdigest()
    == "c686ced2a666b4850b4bb6ccf0748031c3eda9f822de73a34b8979970d90f0c6"
)
fine = Generator(3, 1, 3)
fine.load_state_dict(torch.load(weights, map_location="cpu", weights_only=True))
fine.eval().to(device)


@torch.inference_mode()
def extract(d):
    im = Image.open(next(d.glob("original.*"))).convert("RGBA")
    rgb = Image.new("RGB", im.size, "white")
    rgb.paste(im, mask=im.getchannel("A"))
    thumb = ImageOps.fit(rgb, (128, 148), method=Image.Resampling.LANCZOS)
    thumb.save(d / "thumb.jpg", quality=88)
    rgb = ImageOps.pad(
        rgb, (1024, 1024), color="white", method=Image.Resampling.LANCZOS
    )
    x = torch.tensor(np.array(rgb), device=device).float().permute(2, 0, 1)[None]
    y = fine(x / 255) * 255
    Image.fromarray(y[0, 0].clamp(0, 255).byte().cpu().numpy()).save(d / "line.png")


if __name__ == "__main__":
    for info in sorted(out.glob("*/info.json")):
        d = info.parent
        if not (d / "line.png").exists():
            extract(d)
            print(d.name, flush=True)
