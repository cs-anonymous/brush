import torch
from compare import work, examples, save, np, sys

sys.path.insert(0, str(work / "comfyui_controlnet_aux-main/src"))
from custom_controlnet_aux.diffusion_edge.model import DiffusionEdge, prepare_args  # noqa: E402

model = DiffusionEdge(
    prepare_args(str(work / "Diffusion-Edge/diffusion_edge_natrual.pt"))
).to("cuda")
with torch.inference_mode():
    for key, d, rgb in examples(sys.argv[1:]):
        x = torch.tensor(np.array(rgb)).permute(2, 0, 1)[None] / 255.0
        y = model(x, 2).cpu().numpy()[0, 0]
        print(y.min(), y.max(), y.mean(), flush=True)
        save(d, "edge", 255 * (1 - y))
