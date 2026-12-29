"""Independent extraction passes over the local V4 gallery; never overwrite V4."""

from pathlib import Path
import json
import sys
import functools
import numpy as np
import cv2
from PIL import Image, ImageOps

base = Path(__file__).resolve().parents[2] / "build"
work = base / "extract"
gallery = base / "brush-gallery"
weights = base / "line-art-models"
sys.path[:0] = [str(weights), str(work / "JKLinenet")]
ids = "8659492 7692788 9246148 8755417 6863366 5501779 10653599 5439510".split()
cv2.setNumThreads(2)


def examples(keys=None):
    known = {
        str(row["id"]) for row in json.loads((gallery / "manifest.json").read_text())
    }
    for key in keys or sorted(known):
        if key not in known:
            raise ValueError(f"Unknown gallery id: {key}")
        folder = work / key
        folder.mkdir(exist_ok=True, parents=True)
        original = next((gallery / key).glob("original.*"))
        im = Image.open(original).convert("RGBA")
        rgb = Image.new("RGB", im.size, "white")
        rgb.paste(im, mask=im.getchannel("A"))
        rgb = ImageOps.pad(
            rgb, (1024, 1024), method=Image.Resampling.LANCZOS, color="white"
        )
        print(key, flush=True)
        yield key, folder, rgb


def save(folder, name, a):
    Image.fromarray(np.clip(np.rint(a), 0, 255).astype("uint8")).save(
        folder / (name + ".png")
    )


def baseline():
    import torch
    from detector_anime import UnetGenerator
    from torch import nn

    norm = functools.partial(nn.InstanceNorm2d, affine=False, track_running_stats=False)
    anime = UnetGenerator(3, 1, 8, 64, norm_layer=norm, use_dropout=False)
    state = torch.load(weights / "netG.pth", map_location="cpu", weights_only=True)
    anime.load_state_dict({k.removeprefix("module."): v for k, v in state.items()})
    anime.eval().cuda()
    with torch.inference_mode():
        for key, d, rgb in examples(sys.argv[2:]):
            rgb.save(d / "original.png")
            Image.open(gallery / key / "line.png").save(d / "fine.png")
            x = torch.tensor(np.array(rgb), device="cuda").permute(2, 0, 1)[None]
            save(d, "anime", (anime(x / 127.5 - 1)[0, 0].cpu().numpy() + 1) * 127.5)


def manga():
    import onnxruntime as ort

    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 5
    net = ort.InferenceSession(
        str(work / "MangaLineExtraction-ONNX/line-fp32.onnx"), opt
    )
    for key, d, rgb in examples(sys.argv[2:]):
        x = np.array(rgb.convert("L"), dtype="float32")[None, None]
        save(d, "manga", net.run(None, {"image": x})[0][0, 0])


def jkl():
    from jkl import load_jkl, infer_whole_page, prob_to_lineart_u8

    model = load_jkl(work / "JKLinenet/model/jkl_v1.pt", device="cuda:0")
    for key, d, rgb in examples(sys.argv[2:]):
        save(
            d,
            "jkl",
            prob_to_lineart_u8(infer_whole_page(model, np.array(rgb), device="cuda:0")),
        )


def iid():
    variant = "appearance" if sys.argv[1] == "appearance" else "lighting"
    import torch
    from diffusers import MarigoldIntrinsicsPipeline

    pipe = MarigoldIntrinsicsPipeline.from_pretrained(
        str(work / f"marigold-iid-{variant}-v1-1"),
        variant="fp16",
        torch_dtype=torch.float16,
        local_files_only=True,
    ).to("cuda")
    pipe.set_progress_bar_config(disable=True)
    for key, d, rgb in examples(sys.argv[2:]):
        pred = pipe(
            rgb,
            processing_resolution=768,
            num_inference_steps=4,
            generator=torch.Generator("cuda").manual_seed(42),
        ).prediction
        a = pred[0].astype("float32")
        srgb = np.where(
            a <= 0.0031308, 12.92 * a, 1.055 * np.maximum(a, 0) ** (1 / 2.4) - 0.055
        )
        save(d, sys.argv[1], 255 * (a if variant == "appearance" else srgb))


if __name__ == "__main__":
    {"baseline": baseline, "manga": manga, "jkl": jkl, "iid": iid, "appearance": iid}[
        sys.argv[1]
    ]()
