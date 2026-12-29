# 从成图分别提取线稿与平涂

[本地同步对照](build/extract/index.html) · [离线包](build/extract/comparison.zip) · [逐图指标](metrics/extraction.csv) · [实验代码](src/extract)

固定 32 张 V4 原图，每张输出 5 份线稿和 4 份底色候选。输入按长边 1024 等比缩放，居中补白。原始权重、原图、模型输出与网页留在本地。原 V4 保持不变。后续用 JKL 与补色版底色生成了[四层矢量工程](LIGHT.md)。

## 先看这三张

- 8659492，原神。点击「面部」并切到「叠线对照」。JKLinenet 的睫毛、瞳孔和发梢清晰。Lighting 将蓝色虹膜变成近黑，局部补色找回蓝色，也混入部分高光。额头的装饰在几份平涂中都需要复核。
- 9246148，绝区零。手和脸的投影很强。Lighting 能大幅去掉阴影，头发和袖子连贯，但裙子的细节和原色有损失。用 Mean Shift 可以看出只做平滑会保留大块阴影。
- 8755417，终末地。浅发细线密集。比较 JKLinenet、Manga 与 DiffusionEdge 对刘海和眼睛的取舍。后者更适合提供大轮廓参考。

## Lineart

下表为原图范围内的逐图均值，不含补白。深墨指 8 位灰度 <64，墨区指 <128，小块为墨区中面积 ≤8 像素的八连通分量。不同模型的灰度分布不同，同阈值会让浅灰线断开。这些指标描述直接使用原始结果时的观感和阈值敏感性，不能据此比较真实线条准确率。

|来源|墨区占比|深墨占比|小块数 / 张|
|---|---:|---:|---:|
|[Lineart Fine](https://huggingface.co/lllyasviel/Annotators)（复用 V4 清洗前的 line.png）|3.58%|0.17%|2980|
|[Lineart Anime](https://github.com/lllyasviel/ControlNet-v1-1-nightly)（netG.pth）|2.18%|0.50%|1100|
|[JKLinenet v1](https://github.com/ElyMeteor/JKLinenet)（整图推理）|5.65%|4.00%|260|
|[MangaLineExtraction](https://huggingface.co/hironow/MangaLineExtraction-ONNX)（灰度输入，FP32）|5.64%|2.50%|246|
|[DiffusionEdge](https://github.com/GuHuangAI/DiffusionEdge)（[自然场景权重](https://huggingface.co/hr16/Diffusion-Edge)，单步滑窗，反相显示）|1.10%|0.57%|805|

建议下轮矢量化优先测 JKLinenet，保留 Fine 对照。JKL 的粗黑线可能让相邻笔画粘连，应先检查中心线交叉和眼睫毛连通性，再决定是否沿用 V4 的清洗阈值。DiffusionEdge 预测边缘，无法代表所有扩散式插画重绘方法。

## Flat

[Marigold](https://github.com/prs-eth/Marigold) 的两个模型均使用公开 FP16 权重、768 处理分辨率、4 步、每图种子 42。只取第一项 albedo。Lighting 输出为线性 RGB，显示前转 sRGB。Appearance 已是 sRGB。两者都可能改变原画配色和局部边界。

|候选|局部平坦占比|处理|
|---|---:|---|
|原图|46.89%|基线|
|去线 + Mean Shift|70.55%|JKL 灰度 <184，扩 1 像素，用 Telea 修补后做均值漂移滤波|
|[IID Appearance](https://huggingface.co/prs-eth/marigold-iid-appearance-v1-1)|70.51%|可保留部分眼部结构，部分区域偏灰并残留线条|
|[IID Lighting](https://huggingface.co/prs-eth/marigold-iid-lighting-v1-1)|75.79%|适合估计大面积材质范围，暗色局部可能丢色|
|Lighting + 局部补色|83.92%|在预测很暗而去线原图仍明亮且饱和处混回原色，再做均值漂移。规则作用于全图，不使用人脸框|

平坦占比为 5×5 邻域内各 RGB 通道极差都 ≤8 的像素比例。纯色空图也能达到 100%，不能用它判断材质范围或色彩是否正确。面部框只用于浏览器定位。叠线预览采用正片叠底，不含光影层。建议保留原始 Lighting 与修正版，重点检查标志图案、彩色反光和虹膜，避免将光影烘进底色。

## 本地重跑

从 Brush 根目录执行。需要原有的 build/brush-gallery 和 build/line-art-models 缓存。当前虚拟环境在 build/extract/env，用系统 CUDA PyTorch 2.12，另有 diffusers 0.36.0、transformers 4.57.3、accelerate 1.10.1、onnxruntime 1.32.0、albumentations 1.4.3、yacs、einops、PyWavelets。各推理脚本可在下列命令末尾追加一个或多个图片编号。生成页面需要全部 32 张的结果。

```bash
source build/extract/env/bin/activate
for pass in baseline jkl manga iid appearance; do
    python src/extract/compare.py "$pass"
done
python src/extract/edge.py
python src/extract/flat.py
python src/extract/gallery.py
```

权重放在 build/extract 下。JKLinenet 使用 d346c20 的代码和 model/jkl_v1.pt，已核对仓库 SHA256SUMS。MangaLineExtraction-ONNX 使用 line-fp32.onnx。两份 Marigold 使用同名模型目录，含 tokenizer、配置和 FP16 safetensors。DiffusionEdge 使用 Diffusion-Edge/diffusion_edge_natrual.pt，文件名沿用上游拼法。上述 Hugging Face 大文件按 LFS SHA-256 校验。

DiffusionEdge 的推理实现取自 [comfyui_controlnet_aux 31f5a05](https://github.com/Fannovel16/comfyui_controlnet_aux/tree/31f5a0558a8453ba1305d5fc10b4f75ed8f82b7c/src/custom_controlnet_aux/diffusion_edge)，解压于 comfyui_controlnet_aux-main。此处仅推理，default.yaml 中将 without_pretrain 设为 True，跳过 taming/modules/losses/lpips.py 的 VGG16 和 LPIPS 初始化下载，随后严格加载 checkpoint 自带的完整 EMA 参数。迁移到其他机器时需要重新准备这些外部依赖。各项目和素材的使用条款分别适用，离线包用于本地对照。
