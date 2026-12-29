# 密集线条与矢量化基线

[文档目录](../README.md) · [当前工作流](../studio.md) · [遮挡设计草案](../design/occlusion.md)

对照彩稿提线、平涂估计、交叉配对、多尺度补线与已有矢量化方法。后续采用的 Restore 参数与联合拟合见[软笔与接笔](restore.md)。

> 历史记录 · 旧版的「当前」「定稿」仅指当时的阶段。标注「本地」的文件需要实验缓存，仓库不随附。

- [从成图分别提取线稿与平涂](#extraction) · `EXTRACTION.md`
- [密集线条的断笔与交叉](#flow) · `FLOW.md`
- [从 JKL 灰度线稿恢复可编辑笔画](#scales) · `SCALES.md`
- [高保真笔画矢量化 · 已有方法能直接用到哪一步](#prior) · `PRIOR.md`

---

<a id="extraction"></a>

## 从成图分别提取线稿与平涂

本地同步对照（本地 `build/extract/index.html`） · 离线包（本地 `build/extract/comparison.zip`） · [逐图指标](../../metrics/extraction.csv) · [实验代码](../../src/extract)

固定 32 张 V4 原图，每张输出 5 份线稿和 4 份底色候选。输入按长边 1024 等比缩放，居中补白。原始权重、原图、模型输出与网页留在本地。原 V4 保持不变。后续用 JKL 与补色版底色生成了[四层矢量工程](shading.md#light)。

### 先看这三张

- 8659492，原神。点击「面部」并切到「叠线对照」。JKLinenet 的睫毛、瞳孔和发梢清晰。Lighting 将蓝色虹膜变成近黑，局部补色找回蓝色，也混入部分高光。额头的装饰在几份平涂中都需要复核。
- 9246148，绝区零。手和脸的投影很强。Lighting 能大幅去掉阴影，头发和袖子连贯，但裙子的细节和原色有损失。用 Mean Shift 可以看出只做平滑会保留大块阴影。
- 8755417，终末地。浅发细线密集。比较 JKLinenet、Manga 与 DiffusionEdge 对刘海和眼睛的取舍。后者更适合提供大轮廓参考。

### Lineart

下表为原图范围内的逐图均值，不含补白。深墨指 8 位灰度 <64，墨区指 <128，小块为墨区中面积 ≤8 像素的八连通分量。不同模型的灰度分布不同，同阈值会让浅灰线断开。这些指标描述直接使用原始结果时的观感和阈值敏感性，不能据此比较真实线条准确率。

|来源|墨区占比|深墨占比|小块数 / 张|
|---|---:|---:|---:|
|[Lineart Fine](https://huggingface.co/lllyasviel/Annotators)（复用 V4 清洗前的 line.png）|3.58%|0.17%|2980|
|[Lineart Anime](https://github.com/lllyasviel/ControlNet-v1-1-nightly)（netG.pth）|2.18%|0.50%|1100|
|[JKLinenet v1](https://github.com/ElyMeteor/JKLinenet)（整图推理）|5.65%|4.00%|260|
|[MangaLineExtraction](https://huggingface.co/hironow/MangaLineExtraction-ONNX)（灰度输入，FP32）|5.64%|2.50%|246|
|[DiffusionEdge](https://github.com/GuHuangAI/DiffusionEdge)（[自然场景权重](https://huggingface.co/hr16/Diffusion-Edge)，单步滑窗，反相显示）|1.10%|0.57%|805|

建议下轮矢量化优先测 JKLinenet，保留 Fine 对照。JKL 的粗黑线可能让相邻笔画粘连，应先检查中心线交叉和眼睫毛连通性，再决定是否沿用 V4 的清洗阈值。DiffusionEdge 预测边缘，无法代表所有扩散式插画重绘方法。

### Flat

[Marigold](https://github.com/prs-eth/Marigold) 的两个模型均使用公开 FP16 权重、768 处理分辨率、4 步、每图种子 42。只取第一项 albedo。Lighting 输出为线性 RGB，显示前转 sRGB。Appearance 已是 sRGB。两者都可能改变原画配色和局部边界。

|候选|局部平坦占比|处理|
|---|---:|---|
|原图|46.89%|基线|
|去线 + Mean Shift|70.55%|JKL 灰度 <184，扩 1 像素，用 Telea 修补后做均值漂移滤波|
|[IID Appearance](https://huggingface.co/prs-eth/marigold-iid-appearance-v1-1)|70.51%|可保留部分眼部结构，部分区域偏灰并残留线条|
|[IID Lighting](https://huggingface.co/prs-eth/marigold-iid-lighting-v1-1)|75.79%|适合估计大面积材质范围，暗色局部可能丢色|
|Lighting + 局部补色|83.92%|在预测很暗而去线原图仍明亮且饱和处混回原色，再做均值漂移。规则作用于全图，不使用人脸框|

平坦占比为 5×5 邻域内各 RGB 通道极差都 ≤8 的像素比例。纯色空图也能达到 100%，不能用它判断材质范围或色彩是否正确。面部框只用于浏览器定位。叠线预览采用正片叠底，不含光影层。建议保留原始 Lighting 与修正版，重点检查标志图案、彩色反光和虹膜，避免将光影烘进底色。

### 本地重跑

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

---

<a id="flow"></a>

## 密集线条的断笔与交叉

同步查看 32 张（本地 `build/brush-flow/index.html`） · 局部截图（本地 `build/brush-flow/comparison.jpg`） · [逐图结果](../../metrics/brush-flow.csv)

默认显示第 16 张《明日方舟：终末地》8755417 的眼部。每个窗口可以独立选择原画、JKL、VMV 压缩初稿、上版、自动版。此图另有人工引导版。勾选逐笔分色可以检查一条弧线是否由同一笔绘制。矢量窗口实时解码 B6A，可单独下载。

### 问题定位

JKL 中眉弓很浅，右侧有重影，眼睑和刘海也局部粘连。VMV 转 B6A 的初稿已经出现断眉、短钩、眼睑与发丝绕成小圈。仅凭此对照无法把错误精确归因于 VMV 或初次压缩。后续换接没有消除这些问题。沿着错误路径平滑仍会得到一条走错方向的曲线。

### 自动处理

以 [上一版](shading.md#refined) 的独立线稿为输入，坐标单位取 960 画布像素。按约 1 px 弧长采样，检测约 4 px 尺度上邻近的反向转折。两个转角绝对值都超过 0.105 弧度时，局部混合两种平滑尺度，限制单个采样点移动不超过 1.85 px，再拟合 B6A。此限制不包含量化、重拟合与接笔引起的偏移。去掉至少 80% 采样点落在长笔半宽加 0.8 px 邻域的短笔。端点续接综合方向、宽度和空隙中的 JKL 墨量，按代价从低到高连接，禁止重复使用端点或形成环。接笔后重新拟合压感。

|32 张|上版|自动|
|---|---:|---:|
|总笔数|14,349|13,458|
|长度小于 10 px|1,724|1,459|
|几何锚点|95,497|92,814|
|连续反向转折|1,495|800|
|平均墨量重合度|0.7408|0.7263|

浏览器测量时沿曲线约每 4 px 取一次方向，统计相邻两次转角符号相反且绝对值均超过 0.12 弧度的次数。这是抖动的近似指标，真实 S 形也可能计入。重合度取两倍逐像素最小墨量之和除以两幅图总墨量，参考图为 JKL。32 张的反向转折和重合度均下降。早期全笔平滑的两项结果为 751 和 0.6691，因此保留局部版作实验，未替换现有四层工程。

### 局部引导

[眼部配方](../../src/brush-gallery/eye.json) 绑定输入哈希。手工挑选 82 条旧笔，按眉毛、虹膜与下眼睑、睫毛、头发四组指定 32 条替代曲线及压感，剩余笔画走自动处理。每条记录首项为等比例弧长位置的线宽数组，之后是几何点。眉毛由一笔穿过刘海。整图上版 487 笔、自动 442 笔、引导 412 笔。引导结果体现人工取舍，未计入自动指标。旧版 Fill 引用了笔号，替换线稿时还需重新生成共享边界。

下一步优先在密集区域先提出多条完整长弧，再根据沿途墨量、两侧切线和重复覆盖筛选组合，允许一条弧穿过多个交叉点。需要逐眼检查误连、漏线与左右眼风格一致性。

### 复现

需要已有 brush-light 和 brush-refined 缓存与本地 Chrome。第二条 Python 命令运行本地浏览器检查并写入 CSV。

```bash
PYTHONPATH=build/fill-study/deps python src/brush-gallery/flow.py
build/extract/env/bin/python src/brush-gallery/flow_page.py
PYTHONPATH=build/fill-study/deps python -m unittest discover -s src/brush-gallery
```

---

<a id="scales"></a>

## 从 JKL 灰度线稿恢复可编辑笔画

32 张同步查看（本地 `build/scales/index.html`） · 双眼提线（本地 `build/scales/compare.jpg`） · 矢量对照（本地 `build/scales/vector.jpg`） · 缺口定位（本地 `build/scales/trace.jpg`） · 更多局部（本地 `build/scales/variants.jpg`）

### 任务与验收

给定一张固定的 JKL 灰度线稿，恢复覆盖整幅图的 B6A 变宽中心线。原画和其他尺度的提线可作为辅助证据。若只提供一张线稿，方法也应能运行。输出的每笔可单选、变宽、移动和重绘。原画真实落笔顺序未知，多个等价解都可接受。先保留原稿的形状和已有细节，再比较编辑质量与复杂度。

1. **外观**。同一坐标系对照 JKL，分别量化漏墨和多画。检查左右眼的外眼角、虹膜边缘、眉弓曲率、发尖和细发丝。单纯调细黑线不能还原所有灰色笔触，透明度与实际线宽需区分。
2. **连接**。交叉处的目标是能单独选中延续的主笔。给眉毛改色时，眼睑和刘海不应随之改色。近邻平行发丝各自独立。遇到真实遮挡，允许有间断，保留多种连接假设。
3. **平顺**。在有图像支持时保留睫毛尖角、折笔、线宽峰谷。比较重复折返、冗余小圈和局部抖动，避免整笔拉平。
4. **完整性和代价**。先按双眼、眉毛、刘海、侧发、其他区域分别验收，最后看整图。给定相近误差再比较笔数、锚点、字节和计算时间。

[上轮人工引导](#flow)由对话模型观察图像后直接编写替换配方。删选 82 条旧笔，指定 32 条新笔的样条插值点及压感，再编码。未逐个移动原曲线的 Bézier 手柄，未训练或批量调用另一个模型。仅一侧眼部和部分发丝，不能充当真值。本轮所有自动结果不含该配方。

### 哪些研究已经解决了部分任务

2026-12-28 按 line drawing vectorization、sketch vectorization、stroke vectorization、anime line art vectorization 等检索 OpenAlex、Crossref、arXiv，结合已有[文献记录](../research/README.md)核对。Semantic Scholar 请求限流。下表依据摘要、项目页或论文，只有 VMV 在本轮实际跑过。[九篇 BibTeX](../research/scale-papers.bib)

|工作|与当前问题直接相关的机制|可用来检验什么|
|---|---|---|
|[Bessmeltsev 与 Solomon，Polyvector Fields](https://doi.org/10.1145/3202661)|交叉附近保留多个局部方向|刘海穿过眉毛时两种方向是否都保留|
|[Guo 等，2019](https://doi.org/10.1111/cgf.13818)|先分成局部曲线，再重建接点拓扑|先验分段是否造成后续无法补回的缺口|
|[Mo 等，2021](https://markmohr.github.io/virtual_sketching/)|动态窗口逐段生成变宽 Bézier|绕开骨架建图的独立基线|
|[Zhang 等，2022](https://doi.org/10.1111/cgf.14485)|以笔画两侧边界连续性判断骨架是否可靠，重建不可信部分|厚睫毛与细发丝粘连时，外边界能否帮助配对|
|[Bao 等，2023](https://doi.org/10.1111/cgf.14787)|初始曲线网全局贴合中心线，再局部优化接点|有先例支持分开做整笔拟合和交叉修复。粗到细优化与多次缩放原画提线是两个实验变量|
|[Liu 等，StripMaker，2023](https://doi.org/10.1145/3592130)|根据感知把已有矢量草图笔画归组|双描眉毛能否归为一笔，同时保护独立发丝|
|[Yan 等，Deep Sketch Vectorization，2024](https://doi.org/10.1145/3658197)|距离场、欠采样图与关键点共同处理多路接点|预测哪些局部值得提升采样密度|
|[Gerstner 等，VMV 2026](https://igl.ethz.ch/projects/involution-stroke-vectorization/)|先恢复中心线再配对分支|当前基线。须分别验证建图后分支是否仍存在、存在的分支是否配对正确|
|[Chen 等，SIGGRAPH 2026](https://doi.org/10.1145/3799902.3811211)|骨架子图分组，以可微高斯渲染联合拟合样条控制点与笔刷纹理|与保持线稿外观最相关。缺少初始路径的区域还需测补笔能力|

已有工作直接研究交叉、变宽笔画、像素拟合和可编辑曲线。多尺度本身不足以主张创新。本轮未查到在同一套二游成稿上，固定 JKL 目标、跨尺度保留多个分支假设、再以独立选笔测试验收的完整对照。这个结论受检索范围限制。

### 多尺度实验

固定图库 32 张。每张原画分别等比补白到 512、1024、1536、2048 再提线，1024 复用旧 JKL。另从相同的 1024 RGB 分别经 Lanczos 和 [Real-ESRGAN ×2](https://huggingface.co/ai-forever/Real-ESRGAN) 到 2048 再提线。第七版将 1024、1536、2048 灰度图缩到 1024 方框取逐像素中位数。JKL 使用默认风格、512 窗、384 步长。各版移除补白后映回原始宽高。例如 8755417 为 850 × 1224。保留整数栅格取整误差，未做局部形变对齐。

[672 对原尺寸比较](../../metrics/scale-pairs.csv)按图等权。重合度为两倍逐像素较小墨量之和除以两图总墨量，墨量为 1 减归一化灰度。**两版一致不能证明哪版更好**。

|版本|平均墨量占画面|与 1024 平均重合度|
|---|---:|---:|
|512|7.15%|0.709|
|1024|6.14%|1|
|1536|6.03%|0.859|
|2048|5.83%|0.826|
|1024 插值到 2048|6.08%|0.830|
|1024 超分到 2048|5.05%|0.771|
|三尺度中位数|5.98%|0.848|

另在截图 8755417、8659492、9246148 上各做 7 种提线 × 2 种矢量化，共 [42 份 B6A](../../metrics/scale-vector.csv)。全图把线稿放进 1024 方框交给 VMV。局部取同一方框坐标下 512 边长区域，再放到 1024 供 VMV 处理。截图的区域从 (240,120) 到 (752,632)，含两眼及附近头发。其余两张按已有脸框中心裁取。比较 VMV 加 B6A 初稿，未做 V4 与人工修线。局部工程仅覆盖裁剪范围，不能用其笔数与整图笔数直接比较。

为避免原尺寸展示中的二次缩放影响评分，直接使用各版补白后的提线，在同一局部 960 × 960 画布测量浏览器矢量重绘。固定目标为原始 1024 JKL。自身目标为该版提线。二者都没有笔画真值。

|提线输入|全图矢量对固定目标|局部矢量对固定目标|局部矢量对自身目标|
|---|---:|---:|---:|
|512|0.591|0.549|0.652|
|1024|0.718|**0.761**|0.761|
|1536|0.677|0.720|0.745|
|2048|0.672|0.693|0.774|
|普通插值|0.687|0.722|0.777|
|学习式超分|0.651|0.677|**0.798**|
|三尺度中位数|0.683|0.728|0.744|

三张的原 JKL 局部放大均提高固定目标重合度。截图从 0.668 到 0.722。超分的线稿看起来更锐利，但会改变浅线、加深右侧睫毛，部分眼睑在矢量化后消失。中位数仍有缠结。局部放大同时改变了上下文，不能把收益完全归给分辨率，也不能从三张推广到全部图库。

### 优先验证的假设

打开「缺口定位」看 8755417 的 2048 局部。输入、中心线预测都有眼睑，导出折线和 B6A 已缺段。此案例缺失发生在中心线预测之后、B6A 之前。尚未区分建图、清理和分支匹配。应先记录各步骤消失的边，再做曲线平滑。

建议固定 1024 作为主目标，只在出现覆盖缺口、多路交叉或跨尺度不一致的区域，调用其他尺度提出候选曲线。结合两侧墨迹边界、交点外切线和线宽，比较保留、重接、分开几种方案。使用同一目标检验重绘，留出一组未调参图，人工标注哪些端点属于同一笔及哪些不能合并。与单尺度局部放大、直接中位数比较。只有在相似外观下能减少断笔和误接，才能证明跨尺度方案值得保留。

### 复现

使用项目既有 32 张图库、JKL、VMV 与 brush-light 缓存。将上面模型库的 RealESRGAN_x2.pth 放在 build/scales 下，SHA256 为 c830d067d54fc767b9543a8432f36d91bc2de313584e8bbfe4ac26a47339e899。超分使用 FP16，256 块，32 像素上下文。查看器与中间文件在忽略目录内。

```bash
build/extract/env/bin/python src/extract/scales.py
python src/extract/scale_report.py
PYTHONPATH=build/fill-study/deps BRUSH_GPU=1 python src/brush-gallery/scale_vector.py 8755417 8659492 9246148
build/extract/env/bin/python src/extract/check_scales.py
```

---

<a id="prior"></a>

## 高保真笔画矢量化 · 已有方法能直接用到哪一步

2026-12-28 · 同步放大三个局部（本地 `build/prior/index.html`） · 交叉线（本地 `build/prior/route.jpg`） · 拟合前后（本地 `build/prior/geometry.jpg`） · 分块密度（本地 `build/prior/patch.jpg`） · [29 份结果](../../metrics/prior.csv)

研究目标见[多尺度实验](#scales)。这轮固定输入，保留现成方法的原生输出。先检查一段眉弓、睫毛或头发能否作为独立路径被选取，再查位置、粗细和灰度。只恢复一张看起来相近的矢量图，仍可能把一根头发拆成多块。

**结论**　已跑通的方法中，VMV 加项目线宽估计最适合继续作为参照。PolyVector 可以提供另一个交叉解释，DeepSketch 可以检查欠采样区。两种中心线都需要另行恢复笔宽。MARVEL 适合看分块重绘的外观代价。未发现能直接替换整条流程、同时解决眼睑误接、完整笔画和外观恢复的现成结果。

### 1. 交叉处的线究竟怎么走

|工作与可用材料|实际解决的问题|对密集插画的判断|
|---|---|---|
|[Polyvector Fields，2019](https://doi.org/10.1145/3202661) · [MIT 代码](https://github.com/bmpix/PolyVectorization)|在可能交叉的位置容纳多个局部方向，沿场追踪并整理为曲线网。|已运行。眼睑形状更简单，部分发丝和眉弓也跟着消失。512 与 1024 都有漏线。|
|[Keypoint-Driven PolyVector Flow，2021](https://puhachov.xyz/publications/keypoint-driven-polyvector-flow/) · [作者仓库](https://github.com/ivanpuhachov/line-drawing-vectorization-polyvector-flow)|端点、尖角和交叉等关键点引导曲线走向与连接。|下载的仓库有预测权重 prediction/best_model_checkpoint.pth。矢量化 CMake 要求 Qt5 和 Gurobi，本机未配置所需 Gurobi，未实测。不能把上一行的结果归给这一篇。|
|[Zhang 等，2022](https://doi.org/10.1111/cgf.14485)|检查墨迹两侧边界的延续性，保留可靠骨架点，再重建不可靠部分。|特别适合检验粗睫毛和细发丝相交。灰度粘连区的边界可靠性尚待验证。未定位到可核实的作者实现。|
|[Bao 等，2023](https://doi.org/10.1111/cgf.14787)|对已有曲线网全局贴合中心线，再细化交叉点局部几何和连通性。|更适合检查已有路径的弯折。未找到直接可用的官方代码，也未确认能补回缺失的整段睫毛。|
|[DeepSketch，2024](https://cragl.cs.gmu.edu/sketchvector/) · [MIT 代码](https://github.com/Nauhcnay/Deep-Sketch-Vectorization) · [权重](https://huggingface.co/waterheater/deepsketch)|由距离场和神经双轮廓提取恢复几何，预测关键点与欠采样区，局部修正连接，支持交互修正。|已运行。拟合前的几何有参考价值。默认线宽无法还原 JKL 的深浅。作者批处理脚本中的可选 Bézier 分支出现异常跨图斜线。|
|[VMV，2026](https://igl.ethz.ch/projects/involution-stroke-vectorization/) · [MIT 代码](https://github.com/verven/InvolutionStrokeVectorization)|预测中心线后为交叉处的入射分支配对。|复用同一输入的既有结果。分支已丢失时，配对无法凭空恢复。当前实测包含项目自己的笔宽估计、压缩与渲染。|
|[StripMaker，2023](https://github.com/squidrice21/StripMaker)|对已有矢量草图中感知上属于一笔的重复笔迹归组。|可研究眉弓双描，输入要先有笔画，存在合并相邻独立发丝的风险。作者要求有许可的 Gurobi，未实测。|

**如何读图**　查看器点「交叉线」，先看画面左侧眉毛通过刘海的地方，再看右眼外眼角。PolyVector 图面较疏，不能用结点少证明配对更好。DeepSketch 的 RDP 版仍有断笔。VMV 细节更齐，但有粘连和小圈。这里没有逐笔标注，无法报告交叉配对正确率。

### 2. Bézier 是如何得到的

- [General Virtual Sketching，2021](https://github.com/MarkMoHR/virtual_sketching)通过动态窗口和连续虚拟笔动作，逐段预测二次 Bézier 和变宽信息。它直接生成中心线与笔宽，是剩余公开工作里最值得优先独立复测的一篇。仓库链接了预训练模型，要求 TensorFlow 1.12–1.15，本轮未搭建旧环境，未验证权重下载。
- DeepSketch 作者的 predict_s1.py 先导出 refine.svg，再做笔画遍历、分组以及可选简化。README 推荐的 --refine --rdp 生成折线。--refine --bezier 调用 fitCurve，生成三次曲线。两者都输出固定 SVG 线宽。截图样例在 1024 输入的拟合前 SVG 没有长斜线，最终 Bézier 版出现穿过面部的长斜线。中间还包含分组，不能直接断定是哪一行代码导致。拟合前的一个 path 包含大量不连续子路径，不能按一个笔画解读。
- [MARVEL，2023](https://doi.org/10.1109/TCSVT.2023.3309786) · [MIT 代码和权重入口](https://github.com/SwordHolderSH/Mang2Vec)。策略模型在分块画布上生成绘制动作，保留本地动作缓存。面向用户导出的 SVG 是有灰度的闭合笔迹形状，含三次曲线和局部裁剪。分块越细越能重建睫毛外观，也越难跨块独立编辑一根长发。作者脚本用 128 像素块和 127 像素原点步距，导出存在位置偏差，未对分数做配准修正。

### 3. 笔刷外观最接近目标的论文

[Chen 等，SIGGRAPH 2026](https://igl.ethz.ch/projects/2DGS-vectorization/) · [论文 PDF](https://igl.ethz.ch/projects/2DGS-vectorization/Paper.pdf) · [Disney 项目](https://studios.disneyresearch.com/2026/07/16/2d-gaussian-splatting-for-bezier-spline-line-art-vectorization/) · [作者主页](https://www.chentianhao.me/) · [作者仓库](https://github.com/chenth44?tab=repositories)

阅读原文第 3、5 节后，最重要的发现是这项工作同时处理初始化、几何、外观和漏笔。

1. **连接**。二值骨架形成八邻域图，结合深度和 DINOv2 特征判断相邻点同属一笔的可能性。交叉处移除低亲和边，三岔口还偏好直行。子图欧拉化后遍历，拟合三次 B 样条再转成 Bézier。近邻的同色发丝是否能靠语义、深度区分，论文没有给出本任务的专项指标。
2. **笔画**。三次 Bézier 链描述中心线，独立函数描述沿归一化弧长变化的宽度。沿法线建立局部坐标，笔刷纹理可以重复和平移，再由高斯采样与可微渲染拟合外观。这与现有 B6A 的几何和压感分离相容。原生纹理、透明度分布以及曲线类型不能无损写进当前 B6A。
3. **平滑与补笔**。优化约束相邻曲段连接和过大曲率，剔除低透明度笔画，按 Chamfer 距离简化控制点。用距离变换检测未覆盖的前景并添加新 Bézier。上一轮眼睑缺口有对应机制，但补出的几段能否成为完整一笔仍要检查。
4. **两套配置**。第 5.1 节纯线稿采用每笔恒宽、1×1 纹理、200 次迭代且仅用重建损失。纹理线稿使用八次宽度多项式、16×32 纹理、1000 次迭代和几何约束。不能把纯线稿表格解读成已验证变宽恢复。论文在 369 张基准的干净线稿上报告相对 DeepSketch 的 Chamfer 距离和笔长差分别降低 35.17% 和 55.41%。其表中没有 VMV，也没有这三张 JKL 输入。

截至本轮，以上项目页、第一作者公开仓库及按题名检索的 GitHub 结果未发现完整实现。公开可读的论文与补充材料不足以直接调用。论文提到复杂纹理、噪声仍可能产生多余笔迹。

容易混淆的是 [Liu 等，NeurIPS 2025，Bézier Splatting](https://github.com/xiliu8006/Bezier_splatting)。有官方代码，可优化开放与闭合曲线并转 SVG，依赖指定 gsplat。可用于评估曲线渲染与增删，但没有复现 Chen 的拓扑分组和笔刷纹理流程。本轮没有运行。

### 4. 在相同输入上实测

沿用上轮 8755417、8659492、9246148 的 JKL 1024 局部缓存。三张均为 1024 方形，逐字节核对。对照范围是三个脸部局部，不是 32 张整图。所有方法都没有人工移动控制点。

|方法|三图平均墨量重合度|目标墨迹在输出 2 px 内|输出墨迹在目标 2 px 内|
|---|---:|---:|---:|
|VMV + B6A|0.794|99.3%|96.8%|
|PolyVector 512|0.568|77.9%|约 100%|
|PolyVector 1024|0.357|76.6%|约 100%|
|DeepSketch 512 RDP|0.376|82.9%|94.3%|
|DeepSketch 1024 分组拟合前|0.368|84.3%|96.3%|
|DeepSketch 1024 Bézier|0.287|83.9%|77.7%|
|MARVEL 8×8|0.371|61.1%|71.2%|

浏览器在同一白底 1024 画布重绘，取灰度墨量交集的两倍除以两幅总墨量。后两列把灰度小于 223 的像素视作墨迹，以双向距离容差分别检查漏画和多画，仍受线宽影响。PolyVector 512 的 1 px 线在 1024 画布上约占 2 px。DeepSketch 1024 输出 2048 画布的 1 px 线，归一后约占 0.5 px。这些值反映直接使用导出物的效果，不能当作中心线算法排名。上轮使用 960 评价画布，分数不直接横比。

只在 8755417 增测 MARVEL 16×16 与官方示例 32×32。8、16、32 每边分块的 SVG 分别含 2560、9160、29720 个 path，大小约 0.74、2.74、9.07 MiB。32 档缩小时外观最接近目标，仍能看到分块和灰色块。path 数不等于逻辑笔数。VMV 加 B6A 该局部为 560 笔、19132 字节，文件大小还受到 SVG 文本精度和编码差异影响。

### 5. 工程记录

- DeepSketch 使用作者 full 权重。512 用 GPU，1024 在可用显存下溢出，改用 CPU。命令为 python predict_s1.py --input INPUT --output OUTPUT --refine --bezier --device cpu，512 改为 --device cuda --resize_to 512，另将 --bezier 替换为 --rdp 做推荐配置。跳过写完 SVG 之后依赖外部程序的 PNG 预览。
- PolyVector 按作者 CMake 列表编译无 GUI 的 CLI，OpenCV 4.6、Eigen 3.4、Boost 1.83。输入改为等价的 BGR 原始字节以省去图像编解码依赖。512 输入由区域平均降采样得到。展示时移除作者调试背景图并改为黑线。
- MARVEL 使用作者 actor.pkl，python main.py --img=INPUT --actor=./model/actor.pkl --max_step=40 --divide=8。兼容新版 NumPy 的类型别名和不规则数组。查看器只规范 SVG 的 clipPath 大小写。基线取自上一轮 B6A 初稿。
- [对照与测量脚本](../../src/extract/prior.py)和[查看器模板](../../src/extract/prior.html)依赖本地 build/prior 和 build/scales 缓存。运行 build/extract/env/bin/python src/extract/prior.py 重新生成页面和 CSV。未上传论文代码、模型和图库。文献依据包括作者实现、项目说明、OpenAlex 和上轮检索。Zhang、Bao 两篇采用摘要层面判断，未宣称复现。
