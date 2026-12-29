"""Registered JKL scale sweep and a matched learned SR control."""

import sys
import json
from compare import work, base, gallery, examples
from PIL import Image, ImageOps
import torch
import torch.nn.functional as F
import numpy as np
from jkl import load_jkl, infer_whole_page, prob_to_lineart_u8

root = base / "scales"


@torch.inference_mode()
def upscale(rgb, state):
    def conv(x, k, act=True):
        y = F.conv2d(x, state[k + ".weight"], state[k + ".bias"], padding=1)
        return F.leaky_relu(y, 0.2) if act else y

    def tile(x):
        z = conv(F.pixel_unshuffle(x, 2), "conv_first", False)
        a = z
        for i in range(23):
            b = a
            for j in range(1, 4):
                stack = [b]
                for k in range(1, 6):
                    stack.append(
                        conv(torch.cat(stack, 1), f"body.{i}.rdb{j}.conv{k}", k < 5)
                    )
                b = b + 0.2 * stack[-1]
            a = a + 0.2 * b
        a = z + conv(a, "conv_body", False)
        for k in [1, 2]:
            a = conv(F.interpolate(a, scale_factor=2, mode="nearest"), f"conv_up{k}")
        return conv(conv(a, "conv_hr"), "conv_last", False)

    x = torch.tensor(np.array(rgb), device="cuda").permute(2, 0, 1)[None].half() / 255
    x = F.pad(x, (32,) * 4, mode="reflect")
    out = np.empty((2048, 2048, 3), np.uint8)
    for y in range(0, 1024, 256):
        for u in range(0, 1024, 256):
            q = tile(x[:, :, y : y + 320, u : u + 320])[0, :, 64:-64, 64:-64]
            out[y * 2 : y * 2 + 512, u * 2 : u * 2 + 512] = (
                (q.permute(1, 2, 0).float() * 255)
                .round()
                .clip(0, 255)
                .byte()
                .cpu()
                .numpy()
            )
    return out


def run():
    model = load_jkl(work / "JKLinenet/model/jkl_v1.pt", device="cuda:0")
    weights = torch.load(
        root / "RealESRGAN_x2.pth", map_location="cpu", weights_only=True
    )
    state = {k: v.cuda().half() for k, v in weights.items()}
    keys = sys.argv[1:] or sorted(
        [str(r["id"]) for r in json.loads((gallery / "manifest.json").read_text())],
        key=lambda k: k != "8755417",
    )
    for key, d, rgb in examples(keys):
        dest = root / key
        dest.mkdir(exist_ok=True)
        raw = Image.open(next((gallery / key).glob("original.*"))).convert("RGBA")
        native = Image.new("RGB", raw.size, "white")
        native.paste(raw, mask=raw.getchannel("A"))
        for name in ["1024", "512", "1536", "2048", "interp", "sr"]:
            f = dest / (name + ".png")
            if f.exists():
                continue
            if name == "1024":
                line = np.array(Image.open(d / "jkl.png").convert("L"))
            else:
                if name == "sr":
                    x = upscale(rgb, state)
                elif name == "interp":
                    x = np.array(rgb.resize((2048,) * 2, Image.Resampling.LANCZOS))
                else:
                    x = np.array(
                        ImageOps.pad(
                            native,
                            (int(name),) * 2,
                            Image.Resampling.LANCZOS,
                            color="white",
                        )
                    )
                line = prob_to_lineart_u8(
                    infer_whole_page(model, x, device="cuda:0", window_batch=4)
                )
            Image.fromarray(line).save(f)

        def match(name):
            return np.array(
                Image.open(dest / (name + ".png")).resize(
                    (1024,) * 2, Image.Resampling.LANCZOS
                )
            )

        Image.fromarray(
            np.median([match(k) for k in ["1024", "1536", "2048"]], 0).astype("uint8")
        ).save(dest / "median.png")
        print(key, "ready", flush=True)


if __name__ == "__main__":
    run()
