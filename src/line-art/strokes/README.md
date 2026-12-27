# 图片转真实笔画序列 · VMV 2026 实测

[B3 · 稀疏样条与独立线宽曲线](compact/README.md) · [编辑器](compact/index.html) · [下载两档画谱](compact/B3.zip)

[打开可编辑序列](index.html) · [下载笔画、原始轨迹和解码代码](strokes.zip) · [核验数据](metrics.csv)

**建议先试星见雅第 241 笔**　点击「选中此笔」看横跨画面左侧的一条长线，勾选「只看此笔」，将线宽调到 300%。取消单笔显示后检查邻线是否受影响。八重神子的第 1、2 笔是模型误收的画布边界，可以逐笔删除。

八张图最终得到 7,100 笔，其中七张游戏插画与漫画共 5,793 笔。星见雅的 1,791 段候选线连成 942 笔，仍有 66 笔不足 5 像素。鸣潮双人图有 785 笔，弧长中位数约 50.4 像素。原神三格右侧眼部有细节缺失，终末地纸面边框仍有碎线。

这里的交付对象是一组可以独立执行的黑色圆笔路径。打开 index.html，选择作品，勾选「逐笔分色」就能看出哪些线属于同一笔。点中发丝后勾选「只看此笔」，修改线宽或删除它，再下载整份序列。页面把画谱文本嵌入文件，离线可用，画布没有底图。每个文件的显示顺序来自程序遍历，可以拖动滑块查看前 N 笔。顺序没有经过创作时间推断。

## 先按输出形式选方法

|工作|能取出什么|是否满足逐笔要求|
|---|---|---|
|Lineart Fine、Anime2Sketch、[Paints-UNDO](https://github.com/lllyasviel/Paints-UNDO)|提线位图或中间画面|单独使用无法交付逐笔路径。|
|[Mo 等，SIGGRAPH 2021](https://github.com/MarkMoHR/virtual_sketching)|按虚拟画笔动作生成的 NPZ，含笔状态、二次 Bézier 参数与宽度，提供回放工具。|满足，尤其适合需要模型直接决定下笔顺序和宽度的场景。作者说明 SVG 转换会损失线宽。此次未跑该模型。|
|[Draw This First，2026 预印本](https://arxiv.org/abs/2608.12064)|从图像预测顺序场、笔画分割和掩码，输出按顺序排列的折线。|适合要求先画什么、后画什么的场景。论文摘要不足以确认其输出笔内宽度。|
|[Chen 等，SIGGRAPH 2026](https://igl.ethz.ch/projects/2DGS-vectorization/)|拟合 Bézier 样条、外观与笔刷纹理。|适合优先保留笔刷外观。此次核查论文和作者项目页时未找到可直接运行的官方实现，没有复现。|
|**[Gerstner 等，VMV 2026](https://igl.ethz.ch/projects/involution-stroke-vectorization/)（本次实跑）**|中心线和交叉分支配对，拼成独立路径。|能解决一笔经过交叉点如何继续。本次另估每个点的有效笔宽，写入可直接绘制的序列。|

**为什么选择这套方法**　[论文](https://igl.ethz.ch/projects/involution-stroke-vectorization/stroke-vectorization-via-involution-prediction-vmv-2026-gerstner-et-al.pdf)表 1 在 369 幅线稿上比较四个基线。该方法检测到真值交叉点的比例为 73.7%，其余最高 58.2%。单位弧长笔画数量与真值之比为 1.10，最接近 1。这个比例反映过度拆分倾向。交叉点检出率不能直接解释为分支配对正确率。DeepSketch 的 Chamfer 距离更好（0.37 对 0.52）。这里的领先仅指作者基准内的结构指标。下方样本没有逐笔真值，无法据此宣称在二游插画上排名第一。

## 哪些信息来自模型？

1. 以 1024 方形灰度图为输入。八重神子、原神三格、照片使用上轮 Lineart Fine 输出作为中间图。星见雅、鸣潮双人、终末地、原神双人、绝区零漫画使用先前画布左侧原图转灰度。每张实际送入模型的图都保存为编号加 `-input.png`。八重神子上游只用合成预览，无需访问笔画图层。
2. 从[官方仓库固定版本](https://github.com/verven/InvolutionStrokeVectorization/tree/bba3ae3f874659893d0b62572d181d633ce4c3fe)加载 ResNextUNetLarge、SceneGraphVectorModel 及两份官方权重。前者预测中心线，官方图算法提取候选线段，后者给出分支匹配得分，再用官方匹配程序拼接各笔。采用干净线稿模式，跳过背景归一化。使用 PyTorch 直接加载权重，严格匹配参数。为适应官方推理代码的非填充输入，每幅图将模型形状检查中的 max_objects 设成实际分支数加一。部分样本复用了第一阶段已缓存的预测图。脚本从头运行会重新预测。为加速大图，在局部查询坐标时用按需索引替代反复复制整张图的位置表，不改网络参数和分支评分公式。以绝区零对话漫画复跑，优化前后原始 JSON 逐字节相同。
3. 在绘图程序生成彩色可视化前导出各笔的浮点坐标，保存在 `.json` 的 paths 数组。segments 表示配对前的段数。没有把 SVG 边框当中心线，也没有对模型生成的结果图再次骨架追踪。
4. 模型本身没有预测压感。终末地纸面图先用 25 像素椭圆闭运算估计局部纸色，扣除纸底后用于估宽和 Dice，原始预测路径不变。从输入沿各点法线按 0.25 像素采样墨迹，分别用连续墨量积分、遇到邻线谷值截断并限制交叉处宽度两种估计法。两份画谱分别重绘，每幅取墨迹 Dice 较高者。宽度会受相邻线、灰度和纹理影响。模型连接错误会直接保留，未手工修改。
5. 一条匹配路径对应一行。保留所有路径，包括短线，只删除量化后相邻的重复点。没有按人为设定的预期笔数强行合并。文件保留密集点方便核对，会比较大。

## 文件格式与可验证性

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

## 样本来源与文件

以下作品仅供本地研究检查，权利归各原作者。每个结果独立可读。

|作品与来源|变宽笔画|匹配路径|画谱重绘|
|---|---|---|---|
|原神 · 八重神子，本地 yaemiko_haihu.zip|[Brush](yae.brush)|[JSON](yae.json)|[重绘](yae-render.png)|
|绝区零 · [clearite](https://twitter.com/Clearite/status/1875965474300911954)|[Brush](8676015.brush)|[JSON](8676015.json)|[重绘](8676015-render.png)|
|原神 · [elinanoodles](https://www.pixiv.net/artworks/124792089)|[Brush](9344357.brush)|[JSON](9344357.json)|[重绘](9344357-render.png)|
|鸣潮 · [dl_(dl_6ix)](https://twitter.com/__de_la/status/1866075998493782083)|[Brush](9775430.brush)|[JSON](9775430.json)|[重绘](9775430-render.png)|
|终末地 · [canxue_huanxiang](https://danbooru.donmai.us/posts/12595683)|[Brush](12595683.brush)|[JSON](12595683.json)|[重绘](12595683-render.png)|
|原神 · [nuwy333](https://x.com/NW_338/status/2111422348222140593)|[Brush](12399251.brush)|[JSON](12399251.json)|[重绘](12399251-render.png)|
|绝区零 · [the_freakin_yui](https://twitter.com/the_freakin_yui/status/1873659821603651777)|[Brush](8653296.brush)|[JSON](8653296.json)|[重绘](8653296-render.png)|
|NASA · [Eileen Collins](https://scikit-image.org/docs/stable/api/skimage.data.html#skimage.data.astronaut)|[Brush](photo.brush)|[JSON](photo.json)|[重绘](photo-render.png)|
