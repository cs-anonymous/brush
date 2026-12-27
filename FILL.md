# 从成图和 V4 线稿恢复可编辑的色块与柔光

[从成图恢复底色与独立光影层](SHADING.md) · [论文图 7 交互对照](build/brush-albedo/index.html)

[精简版上的复合填色与局部遮挡](LAYERED.md) · [32 幅交互编辑](build/brush-layered/index.html)

[V4 共享边界实测](TOPOLOGY.md) · [Stroke 与 Fill 定稿及转换实验](PAINT.md) · [32 张基线](COLOR.md) · [核心论文 BibTeX](FILL.bib) · [拟合代码](src/brush-gallery/paint.py)

最值得先读的是 [Law 与 Kang 的图 20、§6.5](https://arxiv.org/pdf/2409.06648) 和 [Du 等人的渐变分层](https://doi.org/10.1145/3592128)。前者展示几片可见颜色怎样合成被遮挡的大形状，后者展示如何用少量带透明度的渐变层表达明暗。两者都能绕开固定的四层分类。要让填充跟着原笔画一起变形，还需单独处理共享边界。

## 现有碎片从哪里来

复核 32 个 project.js，画布均为 960 × 960。当前程序先抽取色块再画线。线稿参与去线和最终描边，填充轮廓独立拟合。即使先画大块，量化后已经分开的连通域也不会因面积排序自动重连。

|观测|结果|含义|
|---|---:|---|
|面积 ≤ 32 px² 的 Fill|99,142 / 162,467，约 61.0%|只占累计图元面积的 1.39%|
|半径 3 px 的 Soft|38,400|32 张全部用满每张 1,200 点|
|半径 7 px 的 Soft|20,800|32 张全部用满每张 650 点|

面积按多边形鞋带公式或圆面积计算，重叠部分重复计入，不能解释为删除这些笔后受影响的像素比例。小块也可能是眼睛高光。两档小软点合计占 69,247 个软点的 85.5%。现有算法只要求软点降低局部误差，可能在补硬边错位。软点是否真在表示柔光，要检查残差方向和跨边界泄漏。

## 1. 原有 Stroke 怎样成为 Fill 边界

|工作|能借用什么|接入限制|
|---|---|---|
|[Vector Graphics Complexes，TOG 2014](https://doi.org/10.1145/2601097.2601169) · [VGC 工程](https://github.com/vgc/vgc)|多个面共享同一条边，同时支持面、边、顶点的叠放顺序。移动一条边可以联动两侧面。|提供表示与编辑操作，仍需从输入图推断哪些边属于哪个面。|
|[SketchConnectivity，TOG 2022](https://www.cs.ubc.ca/labs/imager/tr/2022/SketchConnectivity/) · [源码](https://github.com/enjmiah/SketchConnectivity)|预测端点相接和 T 形连接，结合全局闭合线索区分有意留白与漏接。|附预训练分类器，依赖 Gurobi 授权。输入为矢量草图，自动提取的 V4 线条需要重新验证。|
|[Blender Grease Pencil Fill](https://docs.blender.org/manual/en/latest/grease_pencil/modes/draw/tools/fill.html)|已有笔画和辅助线都能参与围面。可连接近端点，或延长至另一笔。|辅助线可临时生成。要随笔画编辑而保持闭合，需持久保存连接关系。|
|[Split Filling，CVPR 2021](https://lllyasviel.github.io/SplitFilling/)|从线稿和用户色标推断颜色影响范围，控制漏色。|依赖提示并输出着色结果。可尝试从原图采样代替手工色标，仍需另建矢量边。|

**要区分三种边。** 衣袖外缘可直接引用一段墨线。袖口线没接上时，补一小段不可见连接。袖子内部没有描边的硬阴影，则沿原图中持续的颜色跳变另建不可见曲线。后两类都不输出墨色，但证据不同。衣褶等内部装饰线可以只画线，不切面。

## 2. 怎样让大底形穿过遮挡

|工作|恢复方式|适用边界|
|---|---|---|
|[Image Vectorization with Depth，SIAM JIS 2025](https://doi.org/10.1137/24m1692551) · [全文](https://arxiv.org/pdf/2409.06648)|从量化连通域建立前后关系图，消除环，再沿曲率平滑补全被挡区域，最后拟合 Bézier。图 20 的三个橙色碎片在蓝色三角形下连成一个大三角形。|这个例子预先把同色碎片归组。作者在结论中明确留下自动分组问题。凸形偏好可能抹掉发梢和衣摆凹口。附录有伪代码，本次未核实官方实现。|
|[LIVE，CVPR 2022](https://arxiv.org/abs/2206.04655) · [源码](https://github.com/Picsart-AI-Research/LIVE-Layerwise-Image-Vectorization)；[语义简化，CVPR 2025](https://doi.org/10.1109/cvpr52734.2025.00724)|逐步加路径，或先构建粗到细的目标序列，再拟合主体和细节。适合比较固定路径预算下的大形状质量。|粗到细不保证遮挡正确，也不保证与 V4 共用曲线。|
|[VTracer](https://github.com/visioncortex/vtracer)|开源 stacked 模式用覆盖减少带孔轮廓，适合作为速度和复杂度基线。|叠画可以省孔洞，不能保证移开前景后底图成立。|
|[LayerPeeler，SIGGRAPH Asia 2025](https://github.com/kingnobro/LayerPeeler)|先逐次移除上层、生成下方内容，再将相邻结果的差异矢量化。重放时顺序反转。|官方矢量步骤依赖付费 Recraft API，生成漂移会引入差分噪声。适合大遮挡，逐小块调用成本高。|

**PSD 工程能帮助判断什么？** [LayerDivider](https://github.com/mattyamonaca/layerdivider) 通过颜色聚类和混合模式导出 PSD，可参考如何把同一底色的明暗变化放到覆盖层。[See-through](https://github.com/shitagaki-lab/see-through) 提供 [LayerDiff3D 权重](https://huggingface.co/layerdifforg/seethroughv0.0.2_layerdiff3d) 和 PSD 导出脚本，适合验证移开头发后脸部是否完整。两者的栅格图层都还需要转成共享曲线。只需要小范围遮挡补全时，先用几何方法更容易验证。

## 3. Soft 怎样从点变成连续变化

- [Linear Gradient Layer Decomposition，TOG 2023](https://doi.org/10.1145/3592128) 有[作者源码和十组样例](https://github.com/Zhengjun-Du/ImageVectorViaLayerDecomposition)。输入含区域分割，拟合不透明或半透明线性渐变层，支持导出 SVG。仓库以 Windows 和 VS2019 为目标。最适合借鉴大面积肤色、天空、布料的缓慢变化，前提是不要先把渐变量化成几十条色带。
- [Diffusion Curves，TOG 2008](https://doi.org/10.1145/1360612.1360691) 在曲线两侧指定沿程变化的颜色和过渡锐度，通过求解泊松方程生成连续色场。[Hierarchical Diffusion Curves，TOG 2014](https://doi.org/10.1145/2661229.2661275) 在多尺度拉普拉斯域自动追踪曲线，覆盖硬边和柔和变化。与现有中心向外衰减的软笔不同，曲线两侧可以是不同颜色。局部编辑的求解代价需单测。

## 建议的最小实验

以下为工程提案。本次核查了资料和现有输出，尚未在 32 张上运行上述外部方法。

1. **先构造共享边。** 在接点处虚拟切分 V4，用笔号、起止弧长比例和方向引用子段，保留整笔压感。避开笔宽后采样左右色带，只有持续色差或明确轮廓才提出分界。漏接用虚边，硬色差另拟合无墨边。填充环可混用两类几何，先画到墨线中心，再统一描边。
2. **从大底形开始拟合，结合前景证据。** 例如发束把额头分成几片，先用相似底色、轮廓切向和 T 接点提出合并候选。只允许跨过有前景证据的区域。比较分开画和补成整块的可见误差、边界长度及新增控制点。保存通过检验的底形，再覆盖发束。若两片只是颜色接近，保留分离。遮挡区的补全属于假设。
3. **在切出更小的面之前尝试渐变。** 在同一范围比较常色和线性渐变。局部腮红用椭圆软笔，狭长反光用带宽度及透明度曲线的连续 Soft，限制在所属面内。锐利残差优先调整边界。将渐变保存在 Fill 的颜色参数里，无需增加第四种图元。
4. **逐项比较。** 固定 32 张和现有 V4，依次加入共享边、遮挡补全、连续明暗。记录同等重建误差下的实际文件字节、独立控制点、微小 Fill 数、Soft 数，以及按长度计算的可见边界复用率。人工检查移动一根线两侧是否开裂、隐藏发束底色是否连贯。用已知完整底图再叠遮挡的合成样例评测隐藏区，避免用最终合成图的 PSNR 证明补全正确。
