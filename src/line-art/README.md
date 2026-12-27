# 从图片到线稿插画，现有方法能做到哪一步？

**[图片转笔画序列的实测与研究](strokes/README.md) · [逐笔查看和编辑](strokes/index.html)**

2026-12-26 · [八组原图与提线结果，支持放大](index.html) · [模型对照脚本](compare.py)

**如果目标是一张好看的黑白线稿 PNG，已有公开工具值得直接用。** 最稳妥的起点是有明确轮廓的彩色插画。照片需要决定哪些明暗边缘值得画，原本就干净的漫画则可能在再次提线时丢失表情。要展示逐笔绘制，还可以从线稿预测一套新的笔画。仅凭一张合成图无法确定画师当初怎样分层、按什么顺序下笔。

## 一、先看实际结果

三联图从左到右依次为输入、Lineart Anime、Lineart Fine。点击[对照页](index.html)可以打开每张 1024 × 1024 黑白结果。下面是三种不同难度的输入。

### 彩色动漫插画

![八重神子彩色预览和两种提线](results/yae.png)

输入取自本地 yaemiko_haihu.zip 的 CanvasPreview，只读合成预览。模型只收到 RGB，未访问图层、线稿蒙版或笔画。中图主动省略了书封图案和多数衣褶，适合作为简洁底稿。右图保留书封、腮红排线和发束层次，更接近可以直接欣赏的插画，也描出了画布两侧的边界。看完整角色后再放大看手指与书本接触的位置，能更容易判断是否要修。

### 彩色分格插画

![三格插画对照](results/9344357.png)

[elinanoodles 原作](https://www.pixiv.net/artworks/124792089)。第三格最能说明风险。中图保住了帽子和脸形，却几乎完全漏掉眼睛。右图保住了眼睛和表情，但眼部的深色块变成了轮廓和细纹。对于这种分格图，值得试验逐格裁切后提线。本轮保留整图输入以便比较。

### 实拍照片

![NASA 宇航员照片和两种提线](results/photo.png)

[NASA 宇航员 Eileen Collins，scikit-image 示例](https://scikit-image.org/docs/stable/api/skimage.data.html#skimage.data.astronaut)。右图人物、衣服和头盔都清楚，但头发和衣服徽章包含大量细碎边缘，背景火箭也被描出来了。若要得到画师式的人物插画，还涉及省略背景、概括头发、设计五官和安排主次线。这里只测了提线器，没有测试专门的照片风格化模型。

### 已有线条和扫描件

|输入及作者|实测观察|
|---|---|
|[终末地 · canxue_huanxiang](results/12595683.png)|两者都能去纸色，Fine 的头饰和衣饰较清晰。|
|[绝区零 · clearite](results/8676015.png)|输入已经是漂亮的线稿。放大刀柄和腰带，重新提线很难带来净收益。|
|[鸣潮 · dl_(dl_6ix)](results/9775430.png)|原图已有明显的轻重变化。Fine 输出趋向均匀，Anime 在部分轮廓上保留较重的线。|
|[原神 · nuwy333](results/12399251.png)|右侧黑色蝴蝶结在 Anime 输出中大幅消失。|
|[绝区零 · the_freakin_yui](results/8653296.png)|Anime 漏掉黑色椭圆眼睛，Fine 保留外圈，原作的实黑眼神仍发生了变化。|

**证据范围**　既有六幅二游图片里多幅本来就是线稿或接近单色，另加一张彩色画布预览和一张照片。八幅均展示，没有按效果选图。这是小样本目视检查，无配对原画师线稿、独立盲评或成功率估计。不能据此判断哪个模型普遍更好，也没有覆盖厚涂、逆光、大规模群像等情况。

## 二、已有工作分别解决了什么？

### 从彩色图、照片或草稿决定画哪些线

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

### 从线稿恢复可编辑曲线

|工作|解决的问题|如何理解输出|
|---|---|---|
|[Fidelity vs. Simplicity，2016](https://doi.org/10.1145/2897824.2925946)|全局权衡保真与曲线数量、次数，选择简洁连接。|适合研究为什么追踪常变成碎线。|
|[General Virtual Sketching，SIGGRAPH 2021](https://markmohr.github.io/virtual_sketching/)|用动态窗口和虚拟笔逐段画二次 Bézier，支持笔内变宽。|三项任务各有权重，包括干净线稿、粗稿和头像照片。详见下节。|
|[End-to-End Line Drawing Vectorization，AAAI 2022](https://doi.org/10.1609/aaai.v36i4.20379)|Transformer 逐笔预测矢量图元，减少先分割再拟合带来的断笔和错误分组。|关注给定线稿的自动描摹。|
|[MARVEL，IEEE TCSVT](https://doi.org/10.1109/TCSVT.2023.3309786)|强化学习将灰度漫画分解成笔画序列，用精度奖励和剪枝控制冗余。|接近漫画数字化与缩放需求。|
|[Deep Sketch Vectorization，TOG 2024](https://doi.org/10.1145/3658197)|预测距离场、关键点和欠采样区域，处理细线、尖角和复杂连接。|重点在几何结构，也可交互修正拓扑。|
|[Stroke Vectorization via Involution Prediction，VMV 2026](https://igl.ethz.ch/projects/involution-stroke-vectorization/) · [代码](https://github.com/verven/InvolutionStrokeVectorization)|先恢复中心线，再判断交叉点哪些分支沿同一笔延续。在 369 幅人工重建线稿上评测。|输入模拟十种笔刷，中心线目标统一为 0.5 px。适合检查发丝怎样连接。|
|[2D Gaussian Splatting for Bézier Spline Line Art Vectorization，SIGGRAPH 2026](https://doi.org/10.1145/3799902.3811211)|用语义和深度辅助分组，可微渲染联合优化曲线控制点和笔刷纹理。|关注外观和几何同时重建，需计入逐图优化成本。|

### 从成图生成作画过程

|工作|实际生成什么|
|---|---|
|[Paints-UNDO](https://github.com/lllyasviel/Paints-UNDO)|由成画推测类似多次撤销的中间画面，可展示草图、勾线等阶段。中间帧是模型推测。|
|[Draw This First，2026 预印本](https://arxiv.org/abs/2608.12064)|预测笔画顺序场、蒙版和分割，生成有序折线，还能按文本指定顺序。可以从同一幅画构造不同顺序。|
|[JoSTC，TOG 2024](https://github.com/MarkMoHR/JoSTC)|解决二维动画相邻帧的描线和笔画对应，使不同帧之间能追踪同一笔。这和从单张成图推断创作时间线是不同任务。|

## 三、SIGGRAPH 2021 的视频能证明什么？

[作者项目与演示](https://markmohr.github.io/virtual_sketching/) · [论文全文](https://esslab.jp/publications/HaoranSIGRAPH2021.pdf) · [仓库说明](https://github.com/MarkMoHR/virtual_sketching)

1. **不需要 PSD 就能产生逐笔视频。** 作者的测试脚本读取 PNG，网络预测轨迹保存为 NPZ。仓库提供 visualize_drawing.py 查看顺序、gif_making.py 回放、svg_conversion.py 导出。由此可以解释为什么一张扁平图也能产生逐笔绘画效果。这里核对了论文和官方说明，未本地运行该 TensorFlow 模型。
2. **最精彩的复杂线稿要先看输入栏。** 论文图 15 展示已有线稿的矢量化，图 16 展示草稿简化，图 18 的照片实验是 CelebAMask-HQ 的 256 像素人脸。把图 15 的复杂度当成照片转插画能力，会高估结果。
3. **演示存在选择效应。** 官方 README 的 Reproducing Paper Figures 说明起笔位置随机，论文结果经过多次试验筛选。论文第 6 节报告复杂样例即使允许 5,000 段仍漏细线，另有眉鼻错误连接和 T 形交叉分组问题。
4. **不同输出保留的信息不同。** 原生轨迹有段内宽度变化。官方说明两种 SVG 导出方式都会损失部分宽度表现。评估笔触要看原生渲染。
5. **公开视频需逐条判断。** 有预测轨迹和回放工具可以证明技术可行。没有对应视频的输入、工程或生成记录，就无法断言某个视频是否用了 PSD、原生录屏、人工修线或生成式补帧。仅靠画面流畅度也无法认证作者真实笔顺。

## 四、应用判断

- 想把有清楚轮廓的二游彩色插画变为可看的黑白图，先看 Fine，再用 Anime 对照哪些细节可以舍弃。检查眼睫、手指、发梢、重叠饰品和签名。原画已经是线稿时优先保留原线。
- 想把实拍变为有取舍的人物线稿，优先看 Informative Drawings 和 Flow-Guided 的人像示例。希望模仿某种线条语言可看 MixSA。照片里看不到的动漫造型需要模型或画师做创作决定。
- 想欣赏逐笔出现的过程，先看 Virtual Sketching 的输入和回放。若需要可编辑性，再检查曲线在交叉处怎样连接。只想得到黑白 PNG，可以在提线结束后停下。

现有证据足以支持先使用成熟工具。能稳定把任意照片、厚涂或复杂群像一键变成指定画风的出版级线稿，仍超出本次证据范围。

## 五、复现实测

在本目录运行。使用 Python、PyTorch、Pillow、NumPy、scikit-image、OpenCV、tiktoken、einops、huggingface_hub 和 unzip。脚本下载 controlnet-aux 0.0.10 的网络定义及约 235 MB 的固定版本权重，校验 SHA-256。需要相邻目录的 yaemiko_haihu.zip 及已有的 CLIP 预览读取代码。

```sh
bash run.sh /tmp/ink
```

没有可选的六幅本地图片时只运行预览与照片。可选图片以对照页中的数字编号命名，后缀 .jpg，按真实文件内容解码。原图来源见对照页，作品权利归各作者，仅供本地研究。

输入按比例缩放并补白到 1024 方画布。以 controlnet-aux 的 UnetGenerator 和 Generator 加载 [netG.pth 与 sk_model.pth](https://huggingface.co/lllyasviel/Annotators/tree/982e7edaec38759d914a963c48c4726685de7d96)，分别按网络要求归一化，保留白底黑线灰度输出。未使用二值化、筛选、手修或扩散重绘。固定画布与部分 UI 的默认缩放方式不同。此处只报告这两套模型的本地实测，其余工作依据论文、摘要或作者项目说明整理。
