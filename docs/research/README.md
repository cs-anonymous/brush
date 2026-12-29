# 从图像到绘画过程的文献调研

[文档目录](../README.md) · [当前工作流](../studio.md)

本文保留原调研时间和判断。另见[早期转写研究](../history/compact.md#related_work)、[Fill 调研](../history/fill.md#fill)和[遮挡设计](../design/occlusion.md)。

### 引文数据

[brush-order.bib](brush-order.bib) · [fill.bib](fill.bib) · [process.bib](process.bib) · [references.bib](references.bib) · [references.jsonl](references.jsonl) · [related.bib](related.bib) · [scale-papers.bib](scale-papers.bib) · [tween.bib](tween.bib)

[工程目标](../history/product.md#overview) · [Brush 设计与实验](../format/b6a.md)

这三个问题可以用同一张画检验。给定一张人物照片，先决定哪些明暗边缘值得画。拿到线稿后，再判断一根发丝穿过另一根时应接到哪一端。最后才是安排先画头部还是先画衣服。三个阶段分别交付**线稿像素、可编辑路径、绘制计划**，验收方法也不同。

本文整理项目已有的论文、代码与实验记录。跑过的模型包括 Lineart Anime、Lineart Fine 和 VMV 的中心线与分支配对模型。其他条目依据论文、摘要或作者项目说明，不构成统一复测或排名。

## 1. 彩色插画与真实照片生成艺术线稿

插画通常已经完成造型设计，重点在于分辨轮廓、色块与排线。照片还要决定如何概括头发、五官、光影和背景。生成后应单独检查线稿清理是否误删表情或细线。已有干净线稿可以直接进入矢量化。

|工作与原始资料|主要能力|适合的输入与边界|
|---|---|---|
|[sketchKeras](https://github.com/lllyasviel/sketchKeras) · [LineDistiller](https://github.com/hepesu/LineDistiller)|前者用 U-Net 从画作取线，后者用残差网络提取二维插画结构线，另提供数据制作工具。|检查色块、阴影、网点会不会被画成线。输出为像素。|
|[Anime2Sketch](https://github.com/Mukosame/Anime2Sketch)（2021 开源项目）|专攻动漫、插画和漫画提线，提供预训练模型和视频样例。|输入已具备日系造型时很有参考价值。逐帧演示本身不能证明有笔画轨迹。|
|[ControlNet 辅助模型](https://huggingface.co/lllyasviel/Annotators) · [实现](https://github.com/huggingface/controlnet_aux)|Lineart Anime 与 Lineart Fine 可直接输出单通道提线图。项目已运行这两个网络。|用到预处理器即可。以线稿为条件生成彩色图的 ControlNet 主模型是另一个方向。|
|[Photo-Sketching，2019](https://arxiv.org/abs/1901.00542) · [代码](https://github.com/mtli/PhotoSketch)|从人的多种轮廓画法学习照片中哪些轮廓重要。|适合概括真实场景。没有规定要变成二次元五官。|
|[Informative Drawings，CVPR 2022](https://carolineec.github.io/informative_drawings/) · [代码](https://github.com/carolineec/informative-drawings)|非配对训练，用几何和语义约束生成可传递物体结构的线稿，提供 anime_style 等权重。|照片转插画线稿值得先看的项目。风格权重名称不保证角色设计达到特定画师水平。|
|[Flow-Guided Controllable Line Drawing Generation，2023](https://arxiv.org/abs/2307.07540)|预测线条走向，调节粗细、平滑性和连续性。|适合人像照片，希望控制线条表现时参考。流场描述局部方向，不能据此推断真实笔顺。|
|[MixSA，2025 预印本](https://arxiv.org/abs/2501.00816)|借助参考草图和扩散模型的注意力机制控制纹理密度及风格。|适合手头有喜欢的线稿样例、允许一定重绘的情况。应单独检查身份与细节偏移。|
|[Learning to Simplify，2016](https://esslab.jp/~ess/research/sketch/) · [Mastering Sketching，2018](https://esslab.jp/~ess/research/sketch_master/) · [代码](https://github.com/bobbens/sketch_simplification)|从多次试探、重叠的草稿中选出干净主线，后续工作利用额外未配对数据和对抗训练。|适合铅笔草稿。直接套在成稿上也可能删掉有意保留的发丝。|

**项目观察。** 八重神子（本地 `src/line-art/results/yae.png`）、三格插画（本地 `src/line-art/results/9344357.png`）与 NASA 人像（本地 `src/line-art/results/photo.png`）的对照图从左到右为输入、Anime、Fine。Anime 省去了书封图案，也几乎漏掉第三格的眼睛。Fine 保留更多表情细节，同时把部分暗块描成细纹。人像中的背景火箭也被画了出来。对照片可优先比较 Informative Drawings 与 Fine，对漫画则值得比较整页提线和逐格提线。

**验收。** 让标注者分别检查主体可辨性、关键五官保留、背景杂线和线条连续性。提线时若已经丢掉眼睛，后续路径即使完美重建这张 PNG 也无法发现漏画。

## 2. 线稿矢量化

本项目需要可单独移动、调宽和回放的中心线。检查输出时，先看能否取得每笔的路径和沿程宽度，再看交叉点如何连接。只描出墨迹外边界的闭合图形无法直接回答这些问题。

|工作|解决的问题|如何理解输出|
|---|---|---|
|[Fidelity vs. Simplicity，2016](https://doi.org/10.1145/2897824.2925946)|全局权衡保真与曲线数量、次数，选择简洁连接。|适合研究为什么追踪常变成碎线。|
|[General Virtual Sketching，SIGGRAPH 2021](https://markmohr.github.io/virtual_sketching/)|用动态窗口和虚拟笔逐段画二次 Bézier，支持笔内变宽。|三项任务各有权重，包括干净线稿、粗稿和头像照片。详见下节。|
|[End-to-End Line Drawing Vectorization，AAAI 2022](https://doi.org/10.1609/aaai.v36i4.20379)|Transformer 逐笔预测矢量图元，减少先分割再拟合带来的断笔和错误分组。|关注给定线稿的自动描摹。|
|[MARVEL，IEEE TCSVT](https://doi.org/10.1109/TCSVT.2023.3309786)|强化学习将灰度漫画分解成笔画序列，用精度奖励和剪枝控制冗余。|接近漫画数字化与缩放需求。|
|[Deep Sketch Vectorization，TOG 2024](https://doi.org/10.1145/3658197)|预测距离场、关键点和欠采样区域，处理细线、尖角和复杂连接。|重点在几何结构，也可交互修正拓扑。|
|[Stroke Vectorization via Involution Prediction，VMV 2026](https://igl.ethz.ch/projects/involution-stroke-vectorization/) · [代码](https://github.com/verven/InvolutionStrokeVectorization)|先恢复中心线，再判断交叉点哪些分支沿同一笔延续。在 369 幅人工重建线稿上评测。|输入模拟十种笔刷，中心线目标统一为 0.5 px。适合检查发丝怎样连接。|
|[2D Gaussian Splatting for Bézier Spline Line Art Vectorization，SIGGRAPH 2026](https://doi.org/10.1145/3799902.3811211)|用语义和深度辅助分组，可微渲染联合优化曲线控制点和笔刷纹理。|关注外观和几何同时重建，需计入逐图优化成本。|

**为什么选 VMV 作为路径提取基线**　[论文](https://igl.ethz.ch/projects/involution-stroke-vectorization/stroke-vectorization-via-involution-prediction-vmv-2026-gerstner-et-al.pdf)表 1 在 369 幅线稿上比较四个基线。该方法检测到真值交叉点的比例为 73.7%，其余最高 58.2%。单位弧长笔画数量与真值之比为 1.10，最接近 1。这个比例反映过度拆分倾向。交叉点检出率不能直接解释为分支配对正确率。DeepSketch 的 Chamfer 距离更好（0.37 对 0.52）。这里的领先仅指作者基准内的结构指标。项目的八幅样本没有逐笔真值，无法据此宣称在二游插画上排名第一。

**线宽与碎片化要分开测。** VMV 用多种笔刷合成输入，当前推理导出的是匹配路径。项目沿法线估计有效直径。Mo 的原生轨迹直接含变宽信息。两者比较时应分别报告原生重绘、转码损失、断笔和误接。对七段碎线分别减少控制点，结果仍然是七段。检查一根发丝能否一次选中并只加粗这一根，可以揭示整图相似度看不到的连接错误。

## 3. 绘画过程生成

从成图生成绘制动画有两种交付形式。中间帧可以播放作画阶段，有序笔画还能改变起笔方向、快慢和停顿。相邻关键帧之间的角色动作另需跨帧对应。

|工作|实际生成什么|
|---|---|
|[Paints-UNDO](https://github.com/lllyasviel/Paints-UNDO)|由成画推测类似多次撤销的中间画面，可展示草图、勾线等阶段。中间帧是模型推测。|
|[Draw This First，2026 预印本](https://arxiv.org/abs/2608.12064)|预测笔画顺序场、蒙版和分割，生成有序折线，还能按文本指定顺序。可以从同一幅画构造不同顺序。|
|[JoSTC，TOG 2024](https://github.com/MarkMoHR/JoSTC)|解决二维动画相邻帧的描线和笔画对应，使不同帧之间能追踪同一笔。这和从单张成图推断创作时间线是不同任务。|
|[General Virtual Sketching](https://github.com/MarkMoHR/virtual_sketching)|虚拟笔动作可逐段回放，见下文。|
|[Paint Transformer，ICCV 2021](https://arxiv.org/abs/2108.03798)|并行预测绘画笔触集合，适合艺术化重绘。需要另行验证与给定线稿逐笔对应的能力。|

### 如何解读 SIGGRAPH 2021 的逐笔演示

[作者项目与演示](https://markmohr.github.io/virtual_sketching/) · [论文全文](https://esslab.jp/publications/HaoranSIGRAPH2021.pdf) · [仓库说明](https://github.com/MarkMoHR/virtual_sketching)

1. **不需要 PSD 就能产生逐笔视频。** 作者的测试脚本读取 PNG，网络预测轨迹保存为 NPZ。仓库提供 visualize_drawing.py 查看顺序、gif_making.py 回放、svg_conversion.py 导出。由此可以解释为什么一张扁平图也能产生逐笔绘画效果。这里核对了论文和官方说明，未本地运行该 TensorFlow 模型。
2. **最精彩的复杂线稿要先看输入栏。** 论文图 15 展示已有线稿的矢量化，图 16 展示草稿简化，图 18 的照片实验是 CelebAMask-HQ 的 256 像素人脸。把图 15 的复杂度当成照片转插画能力，会高估结果。
3. **演示存在选择效应。** 官方 README 的 Reproducing Paper Figures 说明起笔位置随机，论文结果经过多次试验筛选。论文第 6 节报告复杂样例即使允许 5,000 段仍漏细线，另有眉鼻错误连接和 T 形交叉分组问题。
4. **不同输出保留的信息不同。** 原生轨迹有段内宽度变化。官方说明两种 SVG 导出方式都会损失部分宽度表现。评估笔触要看原生渲染。
5. **公开视频需逐条判断。** 有预测轨迹和回放工具可以证明技术可行。没有对应视频的输入、工程或生成记录，就无法断言某个视频是否用了 PSD、原生录屏、人工修线或生成式补帧。仅靠画面流畅度也无法认证作者真实笔顺。

### 工程选择

先在固定笔画上比较文件顺序、按对象分组的顺序和模型预测顺序。三者使用同一个渲染器，检查最后一帧与静态重绘的一致性、漏笔与重复率，再由人评估运笔连贯性。若只交付中间位图，单独评价阶段衔接，不能据此统计逐笔准确率。角色动画则应检查 JoSTC 一类方法能否保持同一部件跨帧对应，尤其关注遮挡后重新出现的线条。

### 4. 从成图生成逐笔操作和分层 PSD

截至 2026-12-26 的[专项调研、源码与文件核查、实验设计](../history/product.md#process)覆盖 PaintsUndo / PaintsAlter、Daub、code-art、GPT‑6.3 Astra 绘画工具和 B 站案例。重点检查过程回放与最终工程能否从同一份操作记录得到。

## 5. 按编辑需求生成完整对象和下层

2026-12-27。按用户想开关的对象决定粒度，例如“整件外套，包含所有装饰”。保留可重用的完整前景和补全后的下层。文献按 arXiv 版本引用，另核对 See-through 的官方实现，未本地运行这些模型。对照[产品流程与历史备选](../history/product.md#process)。

|工作|证据与适用边界|
|---|---|
|[Referring Layer Decomposition / RefLayer](https://arxiv.org/abs/2602.19358)|接受文字、点、框或掩码，预测指定目标的完整 RGBA。直接对应可变拆分粒度。目标层之外的其余场景仍需补全。|
|[PhotoPeel](https://arxiv.org/abs/2612.11925)|给定图和各层掩码，联合生成多个 RGBA 前景和补好的 RGB 背景。论文主要为照片场景，不能据此推定动漫服装层效果。|
|[RevealLayer](https://arxiv.org/abs/2605.11818) · [Objects Have Consequences](https://arxiv.org/abs/2612.05042)|分别关注可见与隐藏区域、物体移走后留下的投影与反射。可评测残留和无关区域漂移。|
|[AmodalSVG](https://arxiv.org/abs/2604.10940)|先按语义逐层剥离和修补，再对完整对象矢量化。与本项目顺序接近，未证明可生成四个绘画功能层的笔画。|
|[See-through 论文](https://arxiv.org/abs/2602.03749) · [官方代码](https://github.com/shitagaki-lab/see-through) · [默认类别](https://github.com/shitagaki-lab/see-through/blob/fc4440db7c076518e313f378e28b1504e9886a95/common/utils/inference_utils.py#L21-L25)|SIGGRAPH 2026。扩散生成补全部件、预测伪深度，支持 PSD。默认 19 类含 topwear、bottomwear 等，未提供完整人物本体类别。导出可进一步拆分至 23 层。不能假定隐藏服装层就有完整人体，也不能假定外套和内搭已分开。|
|[PHAC](https://arxiv.org/abs/2603.14741)|用姿势等提示补全受遮挡人物，重点保持已可见的外观。外物挡住穿衣人物和推测衣服下的人物本体是两种任务。|
|[Forwardrobe](https://arxiv.org/abs/2607.29106) · [LayerGS](https://arxiv.org/abs/2601.05853)|三维研究中已经分离服装与身体。前者从单图得到可操作的服装资产，后者用二维扩散先验修补三维人体模型中被遮挡的区域。均不能直接当作同画风二维人物本体图层生成的验证。|

最值得比较的是按目标逐层生成与按掩码联合生成。前者便于指定粒度，后者能共同约束前后层。评测既要隐藏外套看内搭，也要单独显示外套看被手臂遮住的衣料。仅靠最终合成相似度无法判断任一隐藏区质量。

## 6. 差分插画的笔画级补间与成本

2026-12-27 · [BibTeX](tween.bib) · [产品流程](../history/product.md#process) · [本地微基准脚本](../../src/brush-gallery/bench-tween.cjs)

**决策**　优先试验固定镜头、已有两幅成图、局部动作的循环插画。若同一动作需要反复改速度、改曲线、切换分辨率，笔画匹配的成本可以分摊。只要一次低分辨率输出时，快速像素补帧是重要竞争方案。关键帧生成费若尚未发生，也要计入总成本。

### 最接近的先例

[LayerInbetween 项目和视频](https://mo-haoran.com/LayerInbetween/) · [作者的 B 站对比](https://www.bilibili.com/video/BV1PtdcB7EVq/) · [论文](https://cislab.hkust-gz.edu.cn/media/documents/_SIGGRAPH_2026__LayerInbetween.pdf) · [代码与模型入口](https://github.com/MarkMoHR/LayerInbetween) · `mo2026layerinbetween`

SIGGRAPH 2026 / TOG。第 3 节要求两张光栅线稿和第一张的矢量描线，笔画链由三次 Bézier 组成。模型寻找可见和受遮挡笔画的一一对应，分层解决遮挡，再对笔画做参数补间。公开代码还依赖光流、深度和 SAM2。我们现有 B6A 为变宽样条，接入需转换曲线并验证笔画链。这里的遮挡层与线稿、平涂、阴影、高光四个功能层含义不同。论文第 6.2 节列出腿部交替歧义、转头、多重遮挡和极粗糙线稿等失败情况。

第 5.3.4 节、图 15 的 11 个样例，同一张 NVIDIA RTX 6000 48 GB，推理时间不含模型准备。各输出共 17 帧含首尾，ToonCrafter 为 16 帧。论文指定三个视频扩散方法输出 512 × 512。下表为读图近似值，未本地复跑。

|方法|每段推理耗时|如何理解|
|---|---:|---|
|LayerInbetween|约 6–45 秒|33 笔、3 层的例子约 6 秒，199 笔、5 层的例子约 45 秒。样例间并非单调关系|
|LayerAnimate|约 21–22 秒|部分复杂样例快于矢量方案|
|ToonCrafter、AniSora|约 56–61 秒|该组测试中均慢于 LayerInbetween|

图中横轴统计整图笔画和层数，不能推导“仅改变 1% 就能省 99%”。论文未计入从独立彩色 PNG 开始的四层提取、矢量化和人工修正。该实验支持线稿补间可行，尚不能证明完整彩稿管线更便宜。

### 其他基线与工程工具

|来源|与产品的关系|
|---|---|
|[OpenToonz](https://opentoonz.readthedocs.io/en/latest/drawing_animation_levels.html) · [CACANi](https://cacani.sg/)|已有矢量补间和辅助着色工具。OpenToonz 依赖笔画数量和方向，最容易的路线是复制首帧后直接改变路径，保留笔画 ID。|
|[JoSTC，SIGGRAPH 2024](https://github.com/MarkMoHR/JoSTC)|联合描线与笔画对应。可先传播母图笔画，再处理无法匹配的部分。|
|[AnimeInbet，ICCV 2023](https://github.com/lisiyao21/AnimeInbet) · [论文](https://arxiv.org/abs/2309.16643) · `siyao2023deep`|输入两张黑白光栅线稿，构图匹配再插值。适合与需要首帧矢量输入的方法对比。|
|[TPS-Inbetween](https://arxiv.org/abs/2408.09131) · `zhu2024thin`|薄板样条用于线条补间，论文讨论轮廓距离小但线条仍断裂的情况，应单测连通性。|
|[AnimeInterp，CVPR 2021](https://github.com/lisiyao21/AnimeInterp) · [论文](https://arxiv.org/abs/2104.02495) · `siyao2021deep`|针对动画大片平涂、少纹理的运动估计，适合作彩色像素基线。|
|[RIFE，ECCV 2022](https://github.com/hzwer/ECCV2022-RIFE) · `huang2020real`|作者报告 RTX 2080 Ti 对 720p 二倍插帧超过 30 FPS。此吞吐与两张相距较远的关键帧间生成整段不同，不能直接横比。|
|[ToonCrafter，SIGGRAPH Asia 2024](https://github.com/ToonCrafter/ToonCrafter) · `xing2024tooncrafter`|生成式补间用于大幅运动和新露出的区域。作为复杂动作对照。|
|[UGSP](https://arxiv.org/abs/2307.16555) · [动态难度预估](https://arxiv.org/abs/2304.12664) · [SPEED](https://arxiv.org/abs/2607.15585) · `cheng2023uncertainty`、`chen2023dynamic`、`zhang2026speed`|已有工作跳过简单区域、按难度选择模型，近期还出现单步扩散补帧。UGSP 在三个通用数据集报告 FLOPs 分别减少 34%、52%、30%，这些比例不能直接换成延迟或价格。|

### 本地验证，已知对应时的成本

复用图库渲染器的 sweep，在 Chromium 160.0.8195.19 无头浏览器的 Canvas 2D 上生成 800 条合成变宽曲线，每条 4 个控制点。修改其中 8、80 或 800 条的中间控制点。512 × 512，17 帧，逐帧读回 RGBA，预热后运行 9 次取中位数。每个单元为准备时间 + 17 帧渲染时间，单位毫秒。

|变化笔数|每帧重建全部几何|静态 Path2D 复用|静态画面缓存|
|---|---:|---:|---:|
|8|0.7 + 328.6|15.9 + 99.1|20.4 + 20.9|
|80|0.6 + 329.3|12.8 + 114.6|17.8 + 42.0|
|800|0.7 + 265.1|无静态笔画|无静态笔画|

在 Brush 项目目录安装好 playwright-core 并将 CHROME_PATH 指向本地 Chromium 后运行 `node src/brush-gallery/bench-tween.cjs`。本机结果受浏览器优化与负载影响。曲线互不遮挡、笔画对应已知，未计匹配、四层分解、生成、视频编码。静态缓存只用于当前缩放倍率的播放，放大后需要重绘。数据不能和上方 GPU 论文耗时相除。彩色实图中要按遮挡层缓存，不能将静态前景压到动态对象后方。

### 下一次实验的判断标准

选同构图的微笑、眨眼、发梢飘动，另用转头作困难对照。微笑主要是曲线形变，眨眼需要处理瞳孔遮挡，转头涉及生成不可见内容。分别记录变化区域占比和实际位移，局部变化小也可能出现拓扑改变。先比较 RIFE、动漫像素补帧、局部笔画补间和视频扩散。独立比较已有关键帧与需从头生成关键帧两种成本。

优先在生成时保存母图笔画 ID 和编辑蒙版。核验未编辑区后按原样复用，变化区内估计对应，平涂和明暗跟随边界变形并裁剪，新增或消失的结构交给遮挡处理、局部重绘或额外关键帧。计首轮端到端耗时、显存、GPU 秒、人工修正时间及改速后重新输出成本。相同输出规格下检查静止区闪烁、线条断裂、漏色和动作自然度。若只需播放成片，所有方案均可缓存视频，需比较重新编辑的收益。
