# V4 路径如何围出共享边界的 Fill

后续实验已完成，见[共享边界填色与编辑](SHARED.md)及[32 幅三档交互对照](build/brush-shared/index.html)。

[32 张交互对照](build/brush-topology/index.html) · [离线包](build/brush-topology.zip) · [逐图数据](build/brush-topology/report.json) · [实验代码](src/brush-gallery/topology.py) · [Brush v1](PAINT.md)

**推荐把构面和决定颜色分开。** 先用平面图保留原笔画来源，再用受约束的 Delaunay 三角剖分（CDT）提出虚边。每个面只是一个候选区域。多个面可以共用一份 Paint，内部装饰线也可以保留墨迹而不切开底色。

## 最相关的现成实现

核查的是 Ciallo 开发分支快照 fdf73f3，下面两套机制可以分别借鉴。

- [StrokeArrangement](https://github.com/ShenCiao/Ciallo/blob/fdf73f3dc5bbc715e5651ef81567cbfe9ec5c32a/Ciallo/Geometry/StrokeArrangement.cs) 和 [Queries](https://github.com/ShenCiao/Ciallo/blob/fdf73f3dc5bbc715e5651ef81567cbfe9ec5c32a/Ciallo/Geometry/StrokeArrangement.Queries.cs) 提供有界面、点定位、路径穿过的面和曲线区间等接口。对应论文里的 Vector Fill。可在编辑器中用 Fill Marker 选面。
- [BucketFillGraph](https://github.com/ShenCiao/Ciallo/blob/fdf73f3dc5bbc715e5651ef81567cbfe9ec5c32a/Ciallo/Geometry/BucketFill/BucketFillGraph.cs) 和 [BucketFillSolver](https://github.com/ShenCiao/Ciallo/blob/fdf73f3dc5bbc715e5651ef81567cbfe9ec5c32a/Ciallo/Geometry/BucketFill/BucketFillSolver.cs) 实现另一条补缝路线。注释明确引用 Blender 和 Delaunay Painting。将笔画设为不可穿越的约束，收缩不能作为补缝边的三角形邻接关系。剩下的补缝候选至少接触一个开放笔画的端点。传播比较路径经过的最窄通道，优先选择瓶颈较宽的路径，再引入竞争种子。查询依赖点击位置，输出外环和孔。开发版代码超出了 2024 论文末尾讨论的后续计划。
- [Blender Grease Pencil Fill](https://docs.blender.org/manual/en/latest/grease_pencil/modes/draw/tools/fill.html) 同时提供 Delaunay 和 Pixel 求解器，适合人工检查同一处断口。Ciallo 的点选填充尚不能替我们从原图推断整幅画的种子和颜色。现有浏览器仍是本地 Canvas2D 查看器，未接入 Ciallo。

## 按子问题选文献

|问题|最值得借用的工作|迁移方式|
|---|---|---|
|相交后如何保留原笔画？|[Dynamic Planar Map Illustration，2007](https://doi.org/10.1145/1276377.1276415)，Adobe Live Paint|仅对派生平面图切边。编辑整笔后，按来源和旧面重叠关系传播颜色。|
|如何从边反查笔画？|[CGAL 2D Arrangements](https://doc.cgal.org/latest/Arrangement_on_surface_2/index.html) 中的 Arrangement with History；[VGC，2014](https://doi.org/10.1145/2601097.2601169)|保留输入曲线与派生边双向索引。一段共线重叠可能有多个来源。相邻面只需反向引用一条边。|
|笔画断开时如何避免漏色？|[Delaunay Painting，2022](https://doi.org/10.1111/cgf.14517)|从颜色提示传播，通过三角形通道竞争分区，支持大缺口与排线。原论文从栅格轮廓出发。我们可直接用 V4 约束边，改从去线原图内部低梯度位置提出色标。|
|什么时候应该保持开口？|[SketchConnectivity，2022](https://www.cs.ubc.ca/labs/imager/tr/2022/SketchConnectivity/) · [实现](https://github.com/enjmiah/SketchConnectivity)|对端点连接、T 接点做概率预测，结合全局闭合性，适合给候选边打分。仓库含预训练分类器，构建依赖 Gurobi。|
|线稿确实缺失怎么办？|[Joint Gap Detection and Inpainting of Line Drawings，CVPR 2017](https://doi.org/10.1109/CVPR.2017.611)|可用预测的线条作为虚边证据。栅格修补本身没有 V4 来源，避免直接回写成可见墨线。|

## 32 张 V4 线稿的对照

画布 960 × 960，不引入画框边，中心线不含宽度。将采样线段吸附到 0.001 px 网格，在交点处分段，再进行 CDT。实验只借用端点候选限制，未实现原论文或 Ciallo 的种子竞争。统计有界面与有效画幅交集，排除外部补白。表内各列为逐图中位数。

|补缝规则|覆盖率|有界面数|面积 ≥ 64 px² 的面数|参与围面的虚边数|
|---|---:|---:|---:|---:|
|不补|5.83%|119.5|51.5|0|
|≤ 3 px 候选全部接入|60.58%|3,172.5|334|3,261|
|≤ 8 px 候选全部接入|65.25%|7,285|517.5|7,436.5|
|≤ 3 px 筛选|58.70%|616.5|312|644.5|

筛选只允许度为 1 的原端点向前半平面连接，以长度加方向惩罚排序，每个悬空端点最多用一次。允许一端接到另一条曲线的采样点。相对 3 px 全接，面数中位数减少 80.6%，覆盖率中位数减少 1.88 个百分点。相近的覆盖率下减少了大量小三角形。此处没有颜色真值，封闭错误的大面也会提高覆盖率。触及画幅边缘的区域常因没有画框而开放，不能将白色直接解释为漏检。

### 输出与验证

- 网页点击右图查看源笔号。每张 JS 保存 nodes、edges、paths、faces。边表索引从 1 开始，环内负号表示反向。外环后跟孔环。前 paths.length 条为真实采样边，每条有 [V4 笔号, 起始弧长比例, 结束弧长比例]，其后为虚边。绘制用共享节点，参数回投用于诊断。
- 目前用中点最近段回投并检查两端误差，不能消除共线多来源歧义。正式版在求交时记录来源，并将连续同源的采样边合回子路径；运动时重算交点。此处保留逐段数组便于检查，不能用诊断文件的大小估算最终 Brush。
- 用一个 10 × 10 正方形加中线验证，两个面以相反符号共用同一条长 10 的边。浏览器已遍历 32 张并验证首图点选。重现需要已有 V4、brush-gradient/manifest.json、Shapely 2.1.2 和 triangle 20250106。实验在 build/fill-study/deps 本地安装 triangle，生产选型需另核其底层 Triangle 授权。

```bash
cd src/brush-gallery
PYTHONPATH=../../build/fill-study/deps python topology.py
```

## 几何预实验提出的后续验证

1. 比较同一原图上手点种子与自动种子。每个区域内部选离墨线较远、去线后颜色变化小的点。用宽通道竞争处理较大断口。画框单独作为可选无墨边，另报触框面。
2. 对相邻面分别拟合常色和线性渐变，再试合并拟合。如果合并代价小且两侧没有持续色差，取消分界，原 Stroke 保持可见。大面内部仍有持续硬色差时再加入无墨曲线。单纯几何补缝无法发现无描边色界。
3. 人工标记少量应连、应断及同色区域，记录误连率、漏色面积、共享路径长度、合并后面数，再与 [旧版量化结果](build/brush-gradient/index.html) 比较重建质量。局部移动一笔，检查两侧面同步与孔洞保持。单层构面不推断前景背后的完整底形，遮挡补全仍按 [分层方案](FILL.md) 单独评估。
