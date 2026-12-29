# 从提线到 B6A 编码

[文档目录](../README.md) · [当前工作流](../studio.md) · [遮挡设计草案](../design/occlusion.md)

沿着提线、VMV、B3 至 B6、压力拟合的顺序，查看几何点和线宽如何分开编码，以及为什么只量化 W。各实验命令使用对应旧目录作为工作目录。

> 历史记录 · 旧版的「当前」「定稿」仅指当时的阶段。标注「本地」的文件需要实验缓存，仓库不随附。

- [从图片到线稿插画，现有方法能做到哪一步？](#intro) · `src/line-art/README.md`
- [图片转真实笔画序列 · VMV 2026 实测](#vmv) · `src/line-art/strokes/README.md`
- [B3 · 独立线宽曲线和稀疏样条](#b3) · `src/line-art/strokes/compact/README.md`
- [B4 · 稀疏线宽与纯字母位移](#b4) · `src/line-art/strokes/compact/b4/README.md`
- [Brush B5 · 加号进位与连续位移](#b5) · `src/line-art/strokes/compact/b5/README.md`
- [B6 · 独立起点、一位数字进位和多峰线宽](#b6) · `src/line-art/strokes/compact/b6/README.md`
- [交叠处的线宽拟合与 50 级字母编码](#pressure) · `src/line-art/strokes/compact/b6/pressure/README.md`

---

<a id="intro"></a>

## 从图片到线稿插画，现有方法能做到哪一步？

**[图片转笔画序列的实测与研究](#vmv) · 逐笔查看和编辑（本地 `src/line-art/strokes/index.html`）**

2026-12-26 · 八组原图与提线结果，支持放大（本地 `src/line-art/index.html`） · [模型对照脚本](../../src/line-art/compare.py)

**如果目标是一张好看的黑白线稿 PNG，已有公开工具值得直接用。** 最稳妥的起点是有明确轮廓的彩色插画。照片需要决定哪些明暗边缘值得画，原本就干净的漫画则可能在再次提线时丢失表情。要展示逐笔绘制，还可以从线稿预测一套新的笔画。仅凭一张合成图无法确定画师当初怎样分层、按什么顺序下笔。

### 一、先看实际结果

三联图从左到右依次为输入、Lineart Anime、Lineart Fine。点击对照页（本地 `src/line-art/index.html`）可以打开每张 1024 × 1024 黑白结果。下面是三种不同难度的输入。

#### 彩色动漫插画

八重神子彩色预览和两种提线（本地 `src/line-art/results/yae.png`）

输入取自本地 yaemiko_haihu.zip 的 CanvasPreview，只读合成预览。模型只收到 RGB，未访问图层、线稿蒙版或笔画。中图主动省略了书封图案和多数衣褶，适合作为简洁底稿。右图保留书封、腮红排线和发束层次，更接近可以直接欣赏的插画，也描出了画布两侧的边界。看完整角色后再放大看手指与书本接触的位置，能更容易判断是否要修。

#### 彩色分格插画

三格插画对照（本地 `src/line-art/results/9344357.png`）

[elinanoodles 原作](https://www.pixiv.net/artworks/124792089)。第三格最能说明风险。中图保住了帽子和脸形，却几乎完全漏掉眼睛。右图保住了眼睛和表情，但眼部的深色块变成了轮廓和细纹。对于这种分格图，值得试验逐格裁切后提线。本轮保留整图输入以便比较。

#### 实拍照片

NASA 宇航员照片和两种提线（本地 `src/line-art/results/photo.png`）

[NASA 宇航员 Eileen Collins，scikit-image 示例](https://scikit-image.org/docs/stable/api/skimage.data.html#skimage.data.astronaut)。右图人物、衣服和头盔都清楚，但头发和衣服徽章包含大量细碎边缘，背景火箭也被描出来了。若要得到画师式的人物插画，还涉及省略背景、概括头发、设计五官和安排主次线。这里只测了提线器，没有测试专门的照片风格化模型。

#### 已有线条和扫描件

|输入及作者|实测观察|
|---|---|
|终末地 · canxue_huanxiang（本地 `src/line-art/results/12595683.png`）|两者都能去纸色，Fine 的头饰和衣饰较清晰。|
|绝区零 · clearite（本地 `src/line-art/results/8676015.png`）|输入已经是漂亮的线稿。放大刀柄和腰带，重新提线很难带来净收益。|
|鸣潮 · dl_(dl_6ix)（本地 `src/line-art/results/9775430.png`）|原图已有明显的轻重变化。Fine 输出趋向均匀，Anime 在部分轮廓上保留较重的线。|
|原神 · nuwy333（本地 `src/line-art/results/12399251.png`）|右侧黑色蝴蝶结在 Anime 输出中大幅消失。|
|绝区零 · the_freakin_yui（本地 `src/line-art/results/8653296.png`）|Anime 漏掉黑色椭圆眼睛，Fine 保留外圈，原作的实黑眼神仍发生了变化。|

**证据范围**　既有六幅二游图片里多幅本来就是线稿或接近单色，另加一张彩色画布预览和一张照片。八幅均展示，没有按效果选图。这是小样本目视检查，无配对原画师线稿、独立盲评或成功率估计。不能据此判断哪个模型普遍更好，也没有覆盖厚涂、逆光、大规模群像等情况。

### 二、已有工作分别解决了什么？

#### 从彩色图、照片或草稿决定画哪些线

|工作与原始资料|主要能力|适合的输入与边界|
|---|---|---|
|[sketchKeras](https://github.com/lllyasviel/sketchKeras) · [LineDistiller](https://github.com/hepesu/LineDistiller)|前者用 U-Net 从画作取线，后者用残差网络提取二维插画结构线，另提供数据制作工具。|检查色块、阴影、网点会不会被画成线。输出为像素。|
|[Anime2Sketch](https://github.com/Mukosame/Anime2Sketch)（2021 开源项目）|专攻动漫、插画和漫画提线，提供预训练模型和视频样例。|输入已具备日系造型时很有参考价值。逐帧演示本身不能证明有笔画轨迹。|
|[ControlNet 辅助模型](https://huggingface.co/lllyasviel/Annotators) · [实现](https://github.com/huggingface/controlnet_aux)|Lineart Anime 与 Lineart Fine 可直接输出单通道提线图。本次运行了这两个网络。|用到预处理器即可。以线稿为条件生成彩色图的 ControlNet 主模型是另一个方向。|
|[Photo-Sketching，2019](https://arxiv.org/abs/1901.00542) · [代码](https://github.com/mtli/PhotoSketch)|从人的多种轮廓画法学习照片中哪些轮廓重要。|适合概括真实场景。没有规定要变成二次元五官。|
|[Informative Drawings，CVPR 2022](https://carolineec.github.io/informative_drawings/) · [代码](https://github.com/carolineec/informative-drawings)|非配对训练，用几何和语义约束生成可传递物体结构的线稿，提供 anime_style 等权重。|照片转插画线稿值得先看的项目。风格权重名称不保证角色设计达到特定画师水平。|
|[Flow-Guided Controllable Line Drawing Generation，2023](https://arxiv.org/abs/2307.07540)|预测线条走向，调节粗细、平滑性和连续性。|适合人像照片，希望控制线条表现时参考。流场描述局部方向，不能据此推断真实笔顺。|
|[MixSA，2025 预印本](https://arxiv.org/abs/2501.00816)|借助参考草图和扩散模型的注意力机制控制纹理密度及风格。|适合手头有喜欢的线稿样例、允许一定重绘的情况。应单独检查身份与细节偏移。|
|[Learning to Simplify，2016](https://esslab.jp/~ess/research/sketch/) · [Mastering Sketching，2018](https://esslab.jp/~ess/research/sketch_master/) · [代码](https://github.com/bobbens/sketch_simplification)|从多次试探、重叠的草稿中选出干净主线，后续工作利用额外未配对数据和对抗训练。|适合铅笔草稿。直接套在成稿上也可能删掉有意保留的发丝。|

#### 从线稿恢复可编辑曲线

|工作|解决的问题|如何理解输出|
|---|---|---|
|[Fidelity vs. Simplicity，2016](https://doi.org/10.1145/2897824.2925946)|全局权衡保真与曲线数量、次数，选择简洁连接。|适合研究为什么追踪常变成碎线。|
|[General Virtual Sketching，SIGGRAPH 2021](https://markmohr.github.io/virtual_sketching/)|用动态窗口和虚拟笔逐段画二次 Bézier，支持笔内变宽。|三项任务各有权重，包括干净线稿、粗稿和头像照片。详见下节。|
|[End-to-End Line Drawing Vectorization，AAAI 2022](https://doi.org/10.1609/aaai.v36i4.20379)|Transformer 逐笔预测矢量图元，减少先分割再拟合带来的断笔和错误分组。|关注给定线稿的自动描摹。|
|[MARVEL，IEEE TCSVT](https://doi.org/10.1109/TCSVT.2023.3309786)|强化学习将灰度漫画分解成笔画序列，用精度奖励和剪枝控制冗余。|接近漫画数字化与缩放需求。|
|[Deep Sketch Vectorization，TOG 2024](https://doi.org/10.1145/3658197)|预测距离场、关键点和欠采样区域，处理细线、尖角和复杂连接。|重点在几何结构，也可交互修正拓扑。|
|[Stroke Vectorization via Involution Prediction，VMV 2026](https://igl.ethz.ch/projects/involution-stroke-vectorization/) · [代码](https://github.com/verven/InvolutionStrokeVectorization)|先恢复中心线，再判断交叉点哪些分支沿同一笔延续。在 369 幅人工重建线稿上评测。|输入模拟十种笔刷，中心线目标统一为 0.5 px。适合检查发丝怎样连接。|
|[2D Gaussian Splatting for Bézier Spline Line Art Vectorization，SIGGRAPH 2026](https://doi.org/10.1145/3799902.3811211)|用语义和深度辅助分组，可微渲染联合优化曲线控制点和笔刷纹理。|关注外观和几何同时重建，需计入逐图优化成本。|

#### 从成图生成作画过程

|工作|实际生成什么|
|---|---|
|[Paints-UNDO](https://github.com/lllyasviel/Paints-UNDO)|由成画推测类似多次撤销的中间画面，可展示草图、勾线等阶段。中间帧是模型推测。|
|[Draw This First，2026 预印本](https://arxiv.org/abs/2608.12064)|预测笔画顺序场、蒙版和分割，生成有序折线，还能按文本指定顺序。可以从同一幅画构造不同顺序。|
|[JoSTC，TOG 2024](https://github.com/MarkMoHR/JoSTC)|解决二维动画相邻帧的描线和笔画对应，使不同帧之间能追踪同一笔。这和从单张成图推断创作时间线是不同任务。|

### 三、SIGGRAPH 2021 的视频能证明什么？

[作者项目与演示](https://markmohr.github.io/virtual_sketching/) · [论文全文](https://esslab.jp/publications/HaoranSIGRAPH2021.pdf) · [仓库说明](https://github.com/MarkMoHR/virtual_sketching)

1. **不需要 PSD 就能产生逐笔视频。** 作者的测试脚本读取 PNG，网络预测轨迹保存为 NPZ。仓库提供 visualize_drawing.py 查看顺序、gif_making.py 回放、svg_conversion.py 导出。由此可以解释为什么一张扁平图也能产生逐笔绘画效果。这里核对了论文和官方说明，未本地运行该 TensorFlow 模型。
2. **最精彩的复杂线稿要先看输入栏。** 论文图 15 展示已有线稿的矢量化，图 16 展示草稿简化，图 18 的照片实验是 CelebAMask-HQ 的 256 像素人脸。把图 15 的复杂度当成照片转插画能力，会高估结果。
3. **演示存在选择效应。** 官方 README 的 Reproducing Paper Figures 说明起笔位置随机，论文结果经过多次试验筛选。论文第 6 节报告复杂样例即使允许 5,000 段仍漏细线，另有眉鼻错误连接和 T 形交叉分组问题。
4. **不同输出保留的信息不同。** 原生轨迹有段内宽度变化。官方说明两种 SVG 导出方式都会损失部分宽度表现。评估笔触要看原生渲染。
5. **公开视频需逐条判断。** 有预测轨迹和回放工具可以证明技术可行。没有对应视频的输入、工程或生成记录，就无法断言某个视频是否用了 PSD、原生录屏、人工修线或生成式补帧。仅靠画面流畅度也无法认证作者真实笔顺。

### 四、应用判断

- 想把有清楚轮廓的二游彩色插画变为可看的黑白图，先看 Fine，再用 Anime 对照哪些细节可以舍弃。检查眼睫、手指、发梢、重叠饰品和签名。原画已经是线稿时优先保留原线。
- 想把实拍变为有取舍的人物线稿，优先看 Informative Drawings 和 Flow-Guided 的人像示例。希望模仿某种线条语言可看 MixSA。照片里看不到的动漫造型需要模型或画师做创作决定。
- 想欣赏逐笔出现的过程，先看 Virtual Sketching 的输入和回放。若需要可编辑性，再检查曲线在交叉处怎样连接。只想得到黑白 PNG，可以在提线结束后停下。

现有证据足以支持先使用成熟工具。能稳定把任意照片、厚涂或复杂群像一键变成指定画风的出版级线稿，仍超出本次证据范围。

### 五、复现实测

在本目录运行。使用 Python、PyTorch、Pillow、NumPy、scikit-image、OpenCV、tiktoken、einops、huggingface_hub 和 unzip。脚本下载 controlnet-aux 0.0.10 的网络定义及约 235 MB 的固定版本权重，校验 SHA-256。需要相邻目录的 yaemiko_haihu.zip 及已有的 CLIP 预览读取代码。

```sh
bash run.sh /tmp/ink
```

没有可选的六幅本地图片时只运行预览与照片。可选图片以对照页中的数字编号命名，后缀 .jpg，按真实文件内容解码。原图来源见对照页，作品权利归各作者，仅供本地研究。

输入按比例缩放并补白到 1024 方画布。以 controlnet-aux 的 UnetGenerator 和 Generator 加载 [netG.pth 与 sk_model.pth](https://huggingface.co/lllyasviel/Annotators/tree/982e7edaec38759d914a963c48c4726685de7d96)，分别按网络要求归一化，保留白底黑线灰度输出。未使用二值化、筛选、手修或扩散重绘。固定画布与部分 UI 的默认缩放方式不同。此处只报告这两套模型的本地实测，其余工作依据论文、摘要或作者项目说明整理。

---

<a id="vmv"></a>

## 图片转真实笔画序列 · VMV 2026 实测

[B3 · 稀疏样条与独立线宽曲线](#b3) · 编辑器（本地 `src/line-art/strokes/compact/index.html`） · 下载两档画谱（本地 `src/line-art/strokes/compact/B3.zip`）

打开可编辑序列（本地 `src/line-art/strokes/index.html`） · 下载笔画、原始轨迹和解码代码（本地 `src/line-art/strokes/strokes.zip`） · [核验数据](../../src/line-art/strokes/metrics.csv)

**建议先试星见雅第 241 笔**　点击「选中此笔」看横跨画面左侧的一条长线，勾选「只看此笔」，将线宽调到 300%。取消单笔显示后检查邻线是否受影响。八重神子的第 1、2 笔是模型误收的画布边界，可以逐笔删除。

八张图最终得到 7,100 笔，其中七张游戏插画与漫画共 5,793 笔。星见雅的 1,791 段候选线连成 942 笔，仍有 66 笔不足 5 像素。鸣潮双人图有 785 笔，弧长中位数约 50.4 像素。原神三格右侧眼部有细节缺失，终末地纸面边框仍有碎线。

这里的交付对象是一组可以独立执行的黑色圆笔路径。打开 index.html，选择作品，勾选「逐笔分色」就能看出哪些线属于同一笔。点中发丝后勾选「只看此笔」，修改线宽或删除它，再下载整份序列。页面把画谱文本嵌入文件，离线可用，画布没有底图。每个文件的显示顺序来自程序遍历，可以拖动滑块查看前 N 笔。顺序没有经过创作时间推断。

### 先按输出形式选方法

|工作|能取出什么|是否满足逐笔要求|
|---|---|---|
|Lineart Fine、Anime2Sketch、[Paints-UNDO](https://github.com/lllyasviel/Paints-UNDO)|提线位图或中间画面|单独使用无法交付逐笔路径。|
|[Mo 等，SIGGRAPH 2021](https://github.com/MarkMoHR/virtual_sketching)|按虚拟画笔动作生成的 NPZ，含笔状态、二次 Bézier 参数与宽度，提供回放工具。|满足，尤其适合需要模型直接决定下笔顺序和宽度的场景。作者说明 SVG 转换会损失线宽。此次未跑该模型。|
|[Draw This First，2026 预印本](https://arxiv.org/abs/2608.12064)|从图像预测顺序场、笔画分割和掩码，输出按顺序排列的折线。|适合要求先画什么、后画什么的场景。论文摘要不足以确认其输出笔内宽度。|
|[Chen 等，SIGGRAPH 2026](https://igl.ethz.ch/projects/2DGS-vectorization/)|拟合 Bézier 样条、外观与笔刷纹理。|适合优先保留笔刷外观。此次核查论文和作者项目页时未找到可直接运行的官方实现，没有复现。|
|**[Gerstner 等，VMV 2026](https://igl.ethz.ch/projects/involution-stroke-vectorization/)（本次实跑）**|中心线和交叉分支配对，拼成独立路径。|能解决一笔经过交叉点如何继续。本次另估每个点的有效笔宽，写入可直接绘制的序列。|

**为什么选择这套方法**　[论文](https://igl.ethz.ch/projects/involution-stroke-vectorization/stroke-vectorization-via-involution-prediction-vmv-2026-gerstner-et-al.pdf)表 1 在 369 幅线稿上比较四个基线。该方法检测到真值交叉点的比例为 73.7%，其余最高 58.2%。单位弧长笔画数量与真值之比为 1.10，最接近 1。这个比例反映过度拆分倾向。交叉点检出率不能直接解释为分支配对正确率。DeepSketch 的 Chamfer 距离更好（0.37 对 0.52）。这里的领先仅指作者基准内的结构指标。下方样本没有逐笔真值，无法据此宣称在二游插画上排名第一。

### 哪些信息来自模型？

1. 以 1024 方形灰度图为输入。八重神子、原神三格、照片使用上轮 Lineart Fine 输出作为中间图。星见雅、鸣潮双人、终末地、原神双人、绝区零漫画使用先前画布左侧原图转灰度。每张实际送入模型的图都保存为编号加 `-input.png`。八重神子上游只用合成预览，无需访问笔画图层。
2. 从[官方仓库固定版本](https://github.com/verven/InvolutionStrokeVectorization/tree/bba3ae3f874659893d0b62572d181d633ce4c3fe)加载 ResNextUNetLarge、SceneGraphVectorModel 及两份官方权重。前者预测中心线，官方图算法提取候选线段，后者给出分支匹配得分，再用官方匹配程序拼接各笔。采用干净线稿模式，跳过背景归一化。使用 PyTorch 直接加载权重，严格匹配参数。为适应官方推理代码的非填充输入，每幅图将模型形状检查中的 max_objects 设成实际分支数加一。部分样本复用了第一阶段已缓存的预测图。脚本从头运行会重新预测。为加速大图，在局部查询坐标时用按需索引替代反复复制整张图的位置表，不改网络参数和分支评分公式。以绝区零对话漫画复跑，优化前后原始 JSON 逐字节相同。
3. 在绘图程序生成彩色可视化前导出各笔的浮点坐标，保存在 `.json` 的 paths 数组。segments 表示配对前的段数。没有把 SVG 边框当中心线，也没有对模型生成的结果图再次骨架追踪。
4. 模型本身没有预测压感。终末地纸面图先用 25 像素椭圆闭运算估计局部纸色，扣除纸底后用于估宽和 Dice，原始预测路径不变。从输入沿各点法线按 0.25 像素采样墨迹，分别用连续墨量积分、遇到邻线谷值截断并限制交叉处宽度两种估计法。两份画谱分别重绘，每幅取墨迹 Dice 较高者。宽度会受相邻线、灰度和纹理影响。模型连接错误会直接保留，未手工修改。
5. 一条匹配路径对应一行。保留所有路径，包括短线，只删除量化后相邻的重复点。没有按人为设定的预期笔数强行合并。文件保留密集点方便核对，会比较大。

### 文件格式与可验证性

```text
!!B2 960 8 16
**W	**G
8 24 12	800,800 920,782 1040,840
```

上面是语法示例。每行先给各点直径，再给各点坐标，中间为制表符。示例第一点在 (100,100)，直径 0.5 像素。W 除以 16，G 除以 8。相邻点之间使用自然三次样条，线宽随弧长线性变化。每行自包含，抬笔以换行表示。没有填充、颜色列、位图或依赖模型的隐向量。这是项目的 B2 文本格式，与 Procreate 同名笔刷预设格式不兼容。

浏览器为方便交互使用密集折线近似，精确解码请用 Python。以下命令在本目录运行。单独解码一份画谱只需要该文件、解码器及 NumPy、SciPy、OpenCV。

```sh
python ../../brush/tsv.py yae.brush check.png
python export.py yae
python package.py
```

第一行只读画谱，第二行从原始路径和输入图重新估宽，第三行校验并打包。校验逐笔核对坐标和点数、线宽数量与正值、解码重绘与保存结果像素一致。metrics.csv 的墨迹 Dice 在 960 方画布上比较灰度覆盖率，分子是两倍逐像素较小覆盖率之和，分母是两图墨量之和。constant_width_dice 是相同路径统一 1 像素的参照。under5px 和 median_arc_px 分别记录 1024 画布上弧长不足 5 像素的笔数和弧长中位数。短线包含文字、细节和噪声，不能直接判为错误。宽度拟合用到了同一张输入图，指标只反映重建，不证明画师的笔顺、连接或真实笔压得到恢复。

重新推理需要 Bash、curl、unzip、PyTorch、torchvision 及[官方 main 依赖](https://github.com/verven/InvolutionStrokeVectorization/blob/bba3ae3f874659893d0b62572d181d633ce4c3fe/main/pyproject.toml)，本次 PuLP 使用 3.3.0。运行 `bash run.sh yae` 处理单张，省略编号处理全部，下载的模型会核验 SHA-256。重新运行会覆盖对应输出。也可以放入自己的 1024 × 1024 白底线稿，命名为编号加 `-input.png`，运行 `bash run.sh 编号`。查看器会同时收录新增编号。

### 样本来源与文件

以下作品仅供本地研究检查，权利归各原作者。每个结果独立可读。

|作品与来源|变宽笔画|匹配路径|画谱重绘|
|---|---|---|---|
|原神 · 八重神子，本地 yaemiko_haihu.zip|Brush（本地 `src/line-art/strokes/yae.brush`）|JSON（本地 `src/line-art/strokes/yae.json`）|重绘（本地 `src/line-art/strokes/yae-render.png`）|
|绝区零 · [clearite](https://twitter.com/Clearite/status/1875965474300911954)|Brush（本地 `src/line-art/strokes/8676015.brush`）|JSON（本地 `src/line-art/strokes/8676015.json`）|重绘（本地 `src/line-art/strokes/8676015-render.png`）|
|原神 · [elinanoodles](https://www.pixiv.net/artworks/124792089)|Brush（本地 `src/line-art/strokes/9344357.brush`）|JSON（本地 `src/line-art/strokes/9344357.json`）|重绘（本地 `src/line-art/strokes/9344357-render.png`）|
|鸣潮 · [dl_(dl_6ix)](https://twitter.com/__de_la/status/1866075998493782083)|Brush（本地 `src/line-art/strokes/9775430.brush`）|JSON（本地 `src/line-art/strokes/9775430.json`）|重绘（本地 `src/line-art/strokes/9775430-render.png`）|
|终末地 · [canxue_huanxiang](https://danbooru.donmai.us/posts/12595683)|Brush（本地 `src/line-art/strokes/12595683.brush`）|JSON（本地 `src/line-art/strokes/12595683.json`）|重绘（本地 `src/line-art/strokes/12595683-render.png`）|
|原神 · [nuwy333](https://x.com/NW_338/status/2111422348222140593)|Brush（本地 `src/line-art/strokes/12399251.brush`）|JSON（本地 `src/line-art/strokes/12399251.json`）|重绘（本地 `src/line-art/strokes/12399251-render.png`）|
|绝区零 · [the_freakin_yui](https://twitter.com/the_freakin_yui/status/1873659821603651777)|Brush（本地 `src/line-art/strokes/8653296.brush`）|JSON（本地 `src/line-art/strokes/8653296.json`）|重绘（本地 `src/line-art/strokes/8653296-render.png`）|
|NASA · [Eileen Collins](https://scikit-image.org/docs/stable/api/skimage.data.html#skimage.data.astronaut)|Brush（本地 `src/line-art/strokes/photo.brush`）|JSON（本地 `src/line-art/strokes/photo.json`）|重绘（本地 `src/line-art/strokes/photo-render.png`）|

---

<a id="b3"></a>

## B3 · 独立线宽曲线和稀疏样条

[B6 · 起点独立成列，数字进位与多峰线宽](#b6) · 编辑器（本地 `src/line-art/strokes/compact/b6/index.html`）

[B5 · 加号进位与连续位移](#b5) · B5 编辑器（本地 `src/line-art/strokes/compact/b5/index.html`）

[B4 · 稀疏线宽和字母进位](#b4) · B3 与 B4 对照编辑器（本地 `src/line-art/strokes/compact/b4/index.html`）

离线编辑器（本地 `src/line-art/strokes/compact/index.html`） · 两档画谱和独立解码器（本地 `src/line-art/strokes/compact/B3.zip`） · [几何与重建指标](../../src/line-art/strokes/compact/metrics.csv) · [编码消融](../../src/line-art/strokes/compact/codecs.csv)

默认打开星见雅第 241 笔。选中「只看此笔」，拖动绿色宽度节点或输入 `3 45:20 4` 后点「应用 W」。这会使线宽从 0.375 px 在 45% 处增到 2.5 px，再收至 0.5 px。蓝色几何点不动。图上点击添加宽度节点，右键移除内部节点。各作品、各档的修改在当前页面内分别保存，刷新前请下载。编辑器用浏览器圆头小线段预览，精确重绘用 Python 的扫掠渲染器。

### 实际效果

从左至右依次是密集 B2、精细 B3、平滑 B3 的 960 画布原尺寸局部，来自星见雅与鸣潮双人图。可比较发丝、脸缘和衣纹。上游是 VMV 2026 的匹配路径和从墨迹估出的宽度。没有重新推理，没有删除、合并或重排任一笔。原图出处及研究用途见仓库的[基线文档](#vmv)。

局部重绘对照（本地 `src/line-art/strokes/compact/comparison.png`）

|作品|精细版 KB|平滑版 KB|密集点 → 平滑几何点|平滑宽度值|
|---|---:|---:|---:|---:|
|星见雅|57.2（本地 `src/line-art/strokes/compact/fine/8676015.brush`）|41.9（本地 `src/line-art/strokes/compact/smooth/8676015.brush`）|108,968 → 6,071|3,892|
|八重神子|36.7（本地 `src/line-art/strokes/compact/fine/yae.brush`）|27.1（本地 `src/line-art/strokes/compact/smooth/yae.brush`）|74,123 → 4,223|2,311|
|原神三格|66.8（本地 `src/line-art/strokes/compact/fine/9344357.brush`）|48.9（本地 `src/line-art/strokes/compact/smooth/9344357.brush`）|130,587 → 7,159|4,569|
|鸣潮双人|85.0（本地 `src/line-art/strokes/compact/fine/9775430.brush`）|62.0（本地 `src/line-art/strokes/compact/smooth/9775430.brush`）|124,228 → 6,547|6,807|
|终末地|59.8（本地 `src/line-art/strokes/compact/fine/12595683.brush`）|43.5（本地 `src/line-art/strokes/compact/smooth/12595683.brush`）|118,561 → 6,695|3,835|
|原神双人|57.4（本地 `src/line-art/strokes/compact/fine/12399251.brush`）|42.7（本地 `src/line-art/strokes/compact/smooth/12399251.brush`）|83,003 → 4,588|4,639|
|绝区零漫画|44.1（本地 `src/line-art/strokes/compact/fine/8653296.brush`）|29.4（本地 `src/line-art/strokes/compact/smooth/8653296.brush`）|42,738 → 2,384|3,613|
|宇航员|58.7（本地 `src/line-art/strokes/compact/fine/photo.brush`）|43.2（本地 `src/line-art/strokes/compact/smooth/photo.brush`）|113,324 → 7,204|3,562|

KB 按 1,000 字节计，均为直接可读的文件，未 gzip。仅这八张图验证了低于 100 KB，文件大小随细节和笔数增长。对应输入为 1024 方形灰度 PNG，大小 188,900 至 417,439 字节。画谱表示 960 方形黑色笔画，解码有损，两者不存储相同信息。SVG 也会因多余控制点、轮廓展开或嵌入图片而变大。本轮输出项目的 .brush，不是 Procreate 笔刷预设。

### 为什么这样拟合

1. 每笔按弧长约 0.5 像素等距采样，沿行进方向做一维高斯平滑，固定首尾。平滑位移限制在简化容差的 1.35 倍，抑制尖角漂移。精细档的标准差、几何容差和宽度容差为 0.78、0.245、0.18 像素，平滑档为 1.45、0.49、0.22 像素。
2. RDP 提出稀疏几何点。量化后重新拟合自然三次样条，在偏离过大的区间补点，最多尝试七轮，容差不是最终逐像素误差保证。几何点是样条经过的点。另按平滑中心线的累计弧长拟合宽度。变化很小时只保留一个宽度。宽度变化复杂的直线也能用两个几何点带多个宽度值。
3. 解码先计算自然三次样条，再用其采样弧长定位宽度百分比。线宽用保形三次 Hermite 插值（PCHIP），避免在节点间过冲。每行单独起落笔。几何变动时宽度节点随长度比例移动。

|八图合计或逐图平均|B2 密集|B3 精细|B3 平滑|
|---|---:|---:|---:|
|笔数|7,100|7,100|7,100|
|几何点|795,532|90,162|44,871|
|宽度值|795,532|45,596|33,228|
|原始字节|10,128,248|465,658|338,657|
|Token|6,286,125|303,926|228,552|
|与输入墨迹 Dice|66.80%|66.06%|65.21%|
|与 B2 重绘墨迹 Dice|100%|90.51%|84.92%|
|累计转角相对 B2|100%|35.26%|16.08%|

墨迹 Dice 按两倍逐像素较小墨量之和除以两图总墨量。输入使用基线灰度图，纸面图沿用基线扣底。转角指标先在各中心线上每 1 px 重采样，累计相邻方向变化绝对值，每图与基线相比再平均。它包含真实弯曲和细节，不能把降低幅度都归为消抖。平滑档有 4,921 笔使用变宽曲线，精细档为 5,462 笔。短线、误连和纸边仍然保留。眼睫、发梢等细节优先查看精细版。宽度来自上游估计，无法证明恢复了画师压感。

### 编码

```text
!!B3 960 4 8
**W	**G
3 45:20 4	400,800 jjJj
```

一行一笔，用 Tab 分开。坐标除以 4 得到像素值，宽度除以 8 得到直径。W 首尾位置省略，中间节点为 整数百分比:宽度。G 第一个点绝对定位。后续每两个分量为一对增量，小写 a 到 z 是 +1 到 +26，大写 A 到 Z 是 −1 到 −26，_ 是 0，较大增量使用带符号十进制。可混写，也可以手写 `400,800 +10+10-10+10`，与上例等价。坐标链每笔重置。精确表达水平和竖直移动只需把不动的分量写作 _。

固定平滑档的全部点与 W，只改 G 编码，表头与换行计入，分词器为 o200k_base。每幅独立统计再求和。对照用的绝对列表和 h/v 只用于计数。

|表示|字节|Token|gzip 字节|
|---|---:|---:|---:|
|绝对坐标列表|581,348|365,679|252,952|
|连续带符号增量|424,519|300,773|185,869|
|零分量改用 h/v|420,814|297,068|186,331|
|B3 短增量字母与长增量数字混合|338,657|228,552|185,354|

同一批几何点下，混合写法比绝对坐标节省 37.5% Token。精细档节省 54.8%，因为短步更多。gzip 后带符号增量和混合写法相差不大，存储和模型上下文应分别评价。总节省的大部分来自拟合。若训练专用分词器，需重新比较。

### 复现

下载包解压后执行 `python tsv.py smooth/8676015.brush check.png`。只需 NumPy、SciPy 和 OpenCV。仓库中在本目录执行以下命令，额外需要 tiktoken 和 Pillow。脚本读取上一级的 B2 基线，单独写入本目录。measure.py 检查笔数、端点、可逆增量编码、线宽正值和重绘像素。

```sh
python fit.py 8676015 yae 9344357 9775430 12595683 12399251 8653296 photo
python measure.py
python build.py
python ../../../brush/tsv.py smooth/8676015.brush check.png
```

---

<a id="b4"></a>

## B4 · 稀疏线宽与纯字母位移

对照编辑器（本地 `src/line-art/strokes/compact/b4/index.html`） · 打包下载（本地 `src/line-art/strokes/compact/b4/B4.zip`） · [逐图结果](../../src/line-art/strokes/compact/b4/metrics.csv) · [编码对照](../../src/line-art/strokes/compact/b4/codecs.csv)

选中星见雅第 53 笔。灰色是原来从输入墨迹拟合的 B3 线宽，绿色是 B4。两者沿同一条几何轨迹。拖动绿色节点或直接修改 W，下载后可用解码器重绘。编辑器允许手工添加额外节点，三节点上限只用于这次自动拟合。

同一条路径上的两种宽度曲线（本地 `src/line-art/strokes/compact/b4/profile.png`）

### VMV 2026 的笔宽在哪里？

[论文 §3.1 和图 3](https://igl.ethz.ch/projects/involution-stroke-vectorization/stroke-vectorization-via-involution-prediction-vmv-2026-gerstner-et-al.pdf)明确区分了十种画笔生成的输入和统一细线目标。[补充材料附录 C](https://igl.ethz.ch/projects/involution-stroke-vectorization/stroke-vectorization-via-involution-prediction-supplemental.pdf)在单线基准上还把输入与输出用相同线宽渲染后再比较。

- [画笔引擎 576–590 行](https://github.com/verven/InvolutionStrokeVectorization/blob/bba3ae3f874659893d0b62572d181d633ce4c3fe/dataset_gen/brushengine/brushengine.py#L576-L590)按给定的 size_profile 或起收笔阶段曲线插值，属于正向渲染。
- [生成样本 148–152 行](https://github.com/verven/InvolutionStrokeVectorization/blob/bba3ae3f874659893d0b62572d181d633ce4c3fe/dataset_gen/drawutils.py#L148-L152)将中心线目标统一设置为 0.4。论文描述生成目标为 0.5 px、模型输出约 1 px 的抗锯齿线。数值来自不同描述，均未将输入的逐点宽度作为回归标签。
- [推理入口](https://github.com/verven/InvolutionStrokeVectorization/blob/bba3ae3f874659893d0b62572d181d633ce4c3fe/main/main.py#L209-L236)输出拼接折线，[绘图函数](https://github.com/verven/InvolutionStrokeVectorization/blob/bba3ae3f874659893d0b62572d181d633ce4c3fe/main/plotutils/plotutils.py#L155-L175)默认 linewidth=1.0。上轮读取的是绘图前的路径，没有丢掉模型预测的宽度字段。

### 线宽

复用 B3 Smooth 的 7,100 笔和 44,871 个几何点。逐笔回到 B2 估宽，沿弧长采样 81 次并平滑，用局部中位数估计两端。比较恒宽、单调渐变、单峰加压三类候选。单峰位置在 25%、40%、50%、60%、75% 中选择，曲线使用保形三次 Hermite 插值。按突出两端的绝对误差加节点代价挑选。阈值是本轮工程选择，未经真人轨迹训练。小于 5 px 的笔画仅用恒宽，长度至少 10 px 且有三个以上几何点（含三个）才允许单峰。

|八图合计或逐图平均|B3 Smooth|B4|
|---|---:|---:|
|宽度值|33,228|11,850|
|宽度值多于几何点的笔数|1,202|0|
|平均每笔宽度值|4.68|1.67|
|与输入墨迹的 Dice|65.21%|64.22%|
|o200k_base Token|228,552|142,827|

3,725 笔恒宽、2,000 笔渐变、1,375 笔单峰。两档重绘的平均墨迹 Dice 为 91.96%。所有八图的输入 Dice 都有所下降。分数只衡量墨量重叠。长笔的多次提按、明暗和交叉处的真实宽度可能被抹平。单张图也无法分辨相同线宽来自压感、笔尖角度、速度还是笔刷映射。

### 格式与编码

```text
!!B4 960 4 8
**W	**G
5 40:12 6	400,800 jj Jj .aa_ _.AI
```

W 与 G 由一个 Tab 分开，每行独立。W 首尾为两端直径，中间用 百分比:直径。宽度除以 8 得像素。G 开头是绝对坐标，此后每个空格隔开的词是一个 x、y 增量对。坐标和增量除以 4 得像素。起点、宽度和位置仍用数字，位移里没有数字。

- 小写为正，大写为负，零写作下划线。绝对值按 Excel 列名的 1 至 26 进位。几个前导点就多读几位字母。每个分量的字母大小写必须一致。
- 示例中四步依次为 (+10,+10)、(−10,+10)、(+27,0)、(0,−35)。26 写 z，27 写 .aa，52 写 .az，53 写 .ba，702 写 .zz，703 写 ..aaa。−53 写 .BA。点号标明字母长度，避免把 .aa 看成两个 +1。
- 大模型生成时可逐词验证。每个移动词必须正好含两个分量，不接受半个进位、混合大小写或零长度移动。换行重置坐标，避免误差跨笔传播。分词长度和解析成功不等于模型绘画能力，尚无模型生成准确率测试。

固定 B4 的全部 W、坐标和路径，分别序列化，计入表头。以下为八份独立文本合计。未分组方案的位移之间无空格。

|增量写法|字节|Token|
|---|---:|---:|
|连续带符号十进制|310,553|218,353|
|原 B3 字母加数字|224,691|146,132|
|每个 + 额外加 26，大小写决定正负，按对分组|241,902|143,049|
|点号进位，按对分组，B4 采用|254,822|142,827|
|点号进位，不分组|224,141|133,324|
|Excel 字母，分量用逗号分开，按对分组|272,156|153,537|

点号分组只比重复加号少 222 Token。选用它主要考虑大位移的长度和按点校验。若优先少 Token，不分组可以再少 9,503 Token，但发生丢字符时更难定位。总节省 85,725 Token 中，82,420 来自稀疏 W，3,305 来自改写 G。

### 复现

下载包中用 `python tsv.py scores/8676015.brush check.png`，依赖 NumPy、SciPy 和 OpenCV。仓库内在本目录运行 `python experiment.py` 和 `python build.py`，另需 tiktoken。项目的 .brush 为可执行的文本画谱，与绘画软件笔刷预设不兼容。样本仅供本地研究，来源见[基线页面](#vmv)。

---

<a id="b5"></a>

## Brush B5 · 加号进位与连续位移

离线编辑器（本地 `src/line-art/strokes/compact/b5/index.html`） · 星见雅画谱（本地 `src/line-art/strokes/compact/b5/scores/8676015.brush`） · [八图实测](../../src/line-art/strokes/compact/b5/metrics.csv)

### 读写

默认打开星见雅第 53 笔。选择 B4 可对照补点前的曲线。打开「展开位移」可用十进制检查每步。文件按行记录笔画，W 和 G 用 Tab 分开，行内没有普通空格。示例中数字起点为 (400,800) 格，宽度曲线先从 5 增到 12，再降到 6。

```text
!!B5	960	4	8
**W	**G
5,40:12,6	400,800jjJj+a__++A
```

从起点后的第一个非数字起读。每个分量为下划线或零到两个加号后接一个字母。每读完两个分量就得到一个控制点的位移。上例依次为 (+10,+10)、(−10,+10)、(+27,0)、(0,−53)。小写为正，大写为负，正 x 向右，正 y 向下。加号只增加绝对值。单点可以只有起点。

|绝对值|1|26|27|52|53|78|
|---|---|---|---|---|---|---|
|正|a|z|+a|+z|++a|++z|
|负|A|Z|+A|+Z|++A|++Z|

每格为 0.25 画布像素。除每分量限制外，采用更严格的两点直线距离限制，要求 0 < Δx² + Δy² ≤ 78²。例如 ++z_ 合法，++zA 超过上限。超限时编码器在原始自然三次样条的对应区间补点，量化后重新检查，直至所有相邻点满足限制。解码器直接拒绝超限步、三次进位、奇数个分量和原地重复点。

宽度单位为 1/8 像素，中间节点用 百分比:宽度 表示。原 B4 的宽度值、百分比、笔数和顺序均保留。补点不增加宽度节点。样条插值及弧长会略变，因此不是无损转换。

### 八张图，7,100 笔

37,771 段中有 1,845 段超过 19.5 像素。几何点由 44,871 增至 46,944。平均重绘墨迹 Dice 为 99.46%，最低是星见雅的 99.15%。参照是 B4 重绘，不代表和原插画的相似度。

|方案|o200k_base Token 总数|
|---|---:|
|原 B4，点号加分组空格|142,827|
|点号连写，不补点|132,054|
|不限加号数，连写，不补点|134,662|
|B5，最多两个加号，连写，超距补点|138,070|

后三项使用相同的 B5 表头和 W 格式，逐文件分词。限制进位比不限进位多 3,408 Token，换来每个位移分量最多三个字符。没有测试大模型实际生成正确率。八份画谱总字节由 254,822 降到 206,278。

下载包中执行 `python tsv.py scores/8676015.brush check.png` 可独立重绘，依赖 NumPy、SciPy、OpenCV。仓库中在本目录运行 `python experiment.py`、`python check.py`、`python build.py` 复现实验并生成编辑器，另需 tiktoken。作品权利归原作者，供本地研究。

---

<a id="b6"></a>

## B6 · 独立起点、一位数字进位和多峰线宽

离线编辑器（本地 `src/line-art/strokes/compact/b6/index.html`） · 下载（本地 `src/line-art/strokes/compact/b6/B6.zip`） · [逐图数据](../../src/line-art/strokes/compact/b6/metrics.csv)

编辑器默认打开星见雅第 837 笔。绿色是 B6 线宽，灰色是 B5。将 O 从 2209,2550 改为 2213,2550，点击移动，整笔向右平移 1 px。W 和 G 保持原样。编辑结果在下载前只保存在页面内，两种字母表分别保存修改。

### 一行一笔

```text
!!B6	960	4	32	26
**W	**O	**G
39,12:40,36:27,61:45,30	2209,2550	a1CBNHDUaSqS1dTs1MrWqWf
```

表头依次为版本、画布边长、每像素坐标格数、每像素直径单位数、字母数。字段用 Tab 分隔。W 是沿弧长的线宽，首尾位置省略，内部用百分比:直径。O 只放绝对起点。G 只放连续位移，无空格，每两个分量构成一次移动。单点笔画末尾保留 Tab，G 为空。

- 下划线为 0，小写正、大写负。字母从 1 开始。进位 0 省略，1 至 9 直接放在字母前。大写让整个分量取负。
- 26 字母版中，z = 26，1a = 27，2A = −53，9z = 260。20 字母版只用 a 到 t，t = 20，1a = 21，9T = −200。两者不能混读。
- 每轴分别限制，26 字母版为 ±65 px，20 字母版为 ±50 px。超限时沿原 B4 曲线补点。对角线允许更长。B5 的 19.5 px 欧氏距离限制不再适用。

|八幅图合计|20 字母|26 字母|
|---|---:|---:|
|新增几何点，相对 B4|62|38|
|几何点|44,933|44,909|
|字节|304,662|296,165|
|Token，o200k_base|209,736|198,929|

两版共用相同 W。按原 B5 的宽度字段及量化精度估算，换成三列与数字进位后，26 字母版共 144,049 Token。原 B5 为 138,070。B6 的成本增加主要来自保留更多线宽变化。未测试模型生成准确率。

### 线宽与取舍

从八张图原有 B2 估宽重新拟合，没有对已压平的 B5 曲线插值来补细节。先用中值和高斯滤波削弱孤立尖刺，按弧长选取有足够突出度且相隔一定距离的峰和谷，再按剩余插值误差补节点。自动结果每笔最多 7 个值，不多于几何点数，短笔使用更低上限。编辑器允许手动调整。线宽步长从 1/8 改为 1/32 px。原 B2 的估计量化步长为 1/16 px，输出的细分精度用于表示平滑后的拟合值，不能解释为新增的压感观测。

7,100 笔共有 26,739 个宽度值，其中 3,408 笔超过三个值，3,477 笔含内部谷值。基于每笔 101 个等弧长位置，对平滑后 B2 估宽求平均绝对误差并按笔平均。B5 为 0.1602 px，保留新节点但继续使用 1/8 px 为 0.1140 px，改用 1/32 px 为 0.1084 px。这是拟合误差，无法证明画师手感。26 字母版对输入墨迹的平均 Dice 从 64.21% 升至 64.86%，绝区零对话漫画一例略降。细节可能含交叉和邻线噪声。

下载包在解压目录执行 `python tsv.py scores/8676015.brush check.png`，依赖 NumPy、SciPy 和 OpenCV。20 字母文件在 base20。仓库本目录中依次执行 `python experiment.py`、`python check.py`、`python build.py`，另需 tiktoken。样本仅供本地研究，作品归原作者，来源见[基线](#vmv)。

### B6W 线宽无损压缩实验

[逐图统计](../../src/line-art/strokes/compact/b6/width_tokens.csv) · 转换器及八幅压缩画谱（本地 `src/line-art/strokes/compact/b6/widths.zip`） · [脚本](../../src/line-art/strokes/compact/b6/width_tokens.py)

对 scores 中 26 字母版用 o200k_base 计数。与 G 内容合并的 Tab 或换行 Token 计入 G，单独成 Token 的分隔符、换行和文件头计入开销。各项之和已对照整文件编码。W 74,230（其中逗号和冒号 33,565），O 33,589，G 74,149，开销 16,961。合计 198,929。

B6W 用两位十进制表示每个数，三位宽度用 00 加原三位数字。按顺序解读为起始宽度、零或多组位置与宽度、结束宽度。只有一个数时为恒宽。保留 B6 的 1/32 px 精度和所有节点。仅支持规范十进制写法，宽度 1 到 999。第 837 笔的 39,12:40,36:27,61:45,30 写为 3912403627614530。保留逗号只合并内部位置与宽度的对照方案占 61,525 Token，全部打包后 W 占 31,544，整批含新文件头共 156,251。按三位切分的数字 Token 可能跨越两位字段，尚未验证模型编辑可靠性。

B6W 是实验传输格式。使用原编辑器或渲染器前先还原 B6。转换只需 Python 3.10+ 标准库。无参数运行需要 tiktoken 及 scores 目录，重新统计并逐字节校验。

```bash
python width_tokens.py pack scores/8676015.brush 8676015.b6w
python width_tokens.py unpack 8676015.b6w restored.brush
```

线宽来源可追溯至 [VMV 推理](../../src/line-art/strokes/predict.py)、[沿法线测量墨量](../../src/line-art/strokes/export.py) 和 [平滑及峰谷拟合](../../src/line-art/strokes/compact/b6/experiment.py)。交叉、邻近线条和透明度均可能干扰测量，W 表示等效黑色圆笔直径。

---

<a id="pressure"></a>

## 交叠处的线宽拟合与 50 级字母编码

打开 index.html，顶部从左到右为输入线稿、B6 初次重建、所选版本的重建。滚轮缩放和拖动平移会同步作用于三张图。输入线稿是送入 VMV 的 1024 px 灰度图。左侧可切到 960 px 评分参考图，终末地在缩放前另做纸色校正。该参考图以 8 位灰度显示，实际计算用浮点墨量。两个重建面板使用评分时保存的 Python 渲染图。

B6 初次重建从中心线法线方向的墨量拟合线宽。精简版重新调整宽度并删减节点，用合成后的整图误差指导选择。两者都与同一参考图比较。软 Dice 等于两倍逐像素墨量较小值之和除以两图总墨量，参考图与自身为 100%。在同一批图上拟合和评分，分数提高不能单独归因于删点。

下方编辑器可在同一笔上切换保峰谷、精简和 B6 初次重建。灰线是初次拟合的线宽，绿线是当前结果。编辑画布是浏览器预览，修改不会改变上方固定对照。下载按钮导出可直接编辑的 B6。所有版本的 O、G 不变。

### 结果

8 幅图共 7,100 笔，其中 7 幅插画或漫画，另有一幅人像。Token 用 o200k_base 统计。Dice 是与输入墨量的软重合度，按图等权平均，越高越好。峰谷按相邻宽度值的严格极值计数，平台不计。

|方案|宽度节点|峰与谷|W Token|整文件 Token|Dice|
|---|---:|---:|---:|---:|---:|
|B6 初次重建|26739|10708|74230|198929|64.86%|
|仅偶数档字母编码|26739|10555|27163|151870|64.89%|
|保峰谷 B6|23151|7768|60566|185265|66.81%|
|保峰谷 B6A|23151|7646|23017|147724|66.72%|
|精简 B6|17055|4261|39160|163859|66.91%|
|精简 B6A|17055|4170|17097|141804|66.84%|

保峰谷版相同节点下，原精度 B6W 用 27002 个 W Token。宽度取偶数写字母、位置保留十进制用 30527 个。二者都取偶数时，B6W 用 27016 个，B6A 用 23017 个。字母和数字交替容易打断分词。Token 数不能直接说明模型生成准确率。

### 拟合

VMV 提供中心线路径与交叉处连接。初始 B6 线宽来自原图法线上的墨量测量。逐笔固定其他笔画，缓存前后笔画合成的透明度，尝试删节点及调整宽度。局部目标为合成墨量绝对误差减去初始 (1−Dice) 乘以合成墨量，再加节点数与线宽总变化惩罚。保峰谷版减小这两项惩罚，同时按其他笔画的透过率约束原节点的偏移。该约束使用线性近似，实际渲染使用 PCHIP。只做一轮顺序优化，存在顺序依赖。交叠处真实线宽无法唯一确定。指标是在拟合用的同一批图上计算的，不能验证真实压感或证明被删除的峰谷都是噪声。

### 格式与使用

gentle/ 为保峰谷版，根目录为精简版。fit/ 是原精度 B6，even/ 是偶数档 B6，alpha/ 是对应的 B6A。B6A 和 even/ 可无损互转。从原精度量化有损，奇数向上取偶，单节点误差最多 1/32 px 和 1 个百分点。现有拟合位置间距至少 5%，外部文件若舍入后位置冲突应先调整节点。

W 按起始宽度、若干对位置与宽度、终止宽度排列，恒宽只写一个值。a 到 z 为 2 至 52，A 到 X 为 54 至 100，Y 和 Z 分别给下一字符增加 100 和 200。宽度单位 1/32 px，位置单位为弧长百分比。星见雅第 837 笔的 tExr 还原为 40,62:48,36。

解压后执行以下命令。格式转换仅需 Python，渲染另需 numpy、scipy、opencv-python。

```bash
python alpha.py unpack gentle/alpha/8676015.brush restored.brush
python tsv.py restored.brush preview.png
```

仓库内运行 optimize.py、compare.py，再分别附加 --gentle 重跑，最后运行 build.py。依赖上级目录的 B6 样本、输入线稿和实验环境。results.csv 和 gentle/results.csv 中 scores 为初始曲线，fit 为优化后曲线。raw、width、both 分别指原精度、只量化线宽、线宽位置同时量化。letters 在 raw 行为原精度字母编码成本估算，width 行用十进制位置，both 行为 B6A 实测。total_default 仅 both 行为 B6A，其余行均为 B6。
