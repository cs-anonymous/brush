# Brush · 动态插画工程与差分展示

[逐图 90% 的多笔拟合](BRUSH-GAUSS.md) · [双眼和逐笔对照](build/fusion/brush-gauss/restore/index.html) · [三笔合一](build/fusion/brush-gauss/restore/triple.png) · [眼部分色](build/fusion/brush-gauss/restore/8755417-compare.png) · [路径包](build/fusion/brush-gauss/restore/paths.zip)

[StripMaker 与 StrokeStrip 联合拟合](BRUSH-GAUSS.md#重描线的联合拟合) · [逐笔查看](build/fusion/brush-gauss/strips/index.html) · [发丝合并示例](build/fusion/brush-gauss/strips/pair.png)

[接笔前清理实验](BRUSH-GAUSS.md#接笔前清理实验) · [逐笔对照](build/fusion/brush-gauss/ordering/index.html) · [眼部与眉毛](build/fusion/brush-gauss/ordering/compare.png)

[Brush 结构清理与遮挡接笔](BRUSH-GAUSS.md) · [眼部分色对照](build/fusion/brush-gauss/structure/compare.png) · [同步对照与单笔检查](build/fusion/brush-gauss/index.html) · [路径和外观包](build/fusion/brush-gauss/paths.zip)

[高斯曲线的压缩、编辑与放大验证](SPLAT.md) · [单笔编辑器](build/fusion/splat/edit.html) · [高斯与路径集成对照](build/fusion/splat/index.html)

[Gaussian Splatting 与路径集成实验](FUSION.md) · [单笔检查与跨尺度补线](build/fusion/index.html)

[已有矢量化方法实测](PRIOR.md) · [交叉线与 Bézier 对照](build/prior/index.html)

[多尺度提线与笔画恢复](SCALES.md) · [双眼与发丝同步对照](build/scales/index.html)

[密集线条与眼部重建](FLOW.md) · [同步放大对照](build/brush-flow/index.html)

[交叉换接与局部柔光](REFINED.md) · [32 张交互对照](build/brush-refined/index.html) · [平滑线稿与共边 Fill](FAIR.md) · [四层矢量插画](LIGHT.md) · [提线与底色实验](EXTRACTION.md) · [提取对照](build/extract/index.html)

从彩色插画提取线稿，将线条编码成可编辑、可变宽的 Bézier 笔画，再用共享边界的色块重建画面。已在 32 张插画上生成可独立显示的线稿、底色、阴影与高光。光影由底色与成图的差异估算。另见[四层模型发布情况](WORKFLOW-RELEASE.md)。

## 快速体验

直接用浏览器打开 [眨眼补间](examples/eye-tween.html)、[填色示例](examples/paint.html) 或 [单笔实验](src/brush-score.html)。以下命令从仓库根目录开始，只需 Python 3.10+ 标准库。

```bash
python verify.py
mkdir -p build
python examples/select.py eye > build/eye.brush
```

验证覆盖 [8 份 B6A 定稿](src/line-art/strokes/compact/b6/pressure/gentle/alpha) 的文件指纹和编码往返。选笔示例保留原画布坐标，输出眼睛的 9 笔。要渲染 PNG，见[最短复现路径](DESIGN.md#最短复现路径)。

| 路径 | 内容 |
|---|---|
| [src/brush](src/brush) | 笔画编解码、渲染和早期实验 |
| [src/line-art](src/line-art) | 提线、中心线矢量化、压感拟合与压缩 |
| [src/brush-gallery](src/brush-gallery) | V4 清洗、共享边界、复合填色和 Web 查看器 |
| [metrics](metrics) | 32 张图的[共享边界](metrics/brush-shared.csv)和[复合填色](metrics/brush-layered.csv)指标 |

实验命令默认从 Brush 仓库根目录执行。`build/` 下的模型缓存、原画图集、交互报告和下载包只保留在本地。旧实验的素材和中间文件也由本目录的 [.gitignore](.gitignore) 排除。文档中链接到这些输出的页面需要在本地生成。完整实验数据齐备后，运行 `python verify.py --full` 可额外核验几何、重绘、Token 和 Dice。

### 填色测试

在 Linux 下安装 Python 依赖并用支持 C++17 的 g++ 编译区域拟合模块。首次运行 tiktoken 需要下载词表。

```bash
python -m pip install numpy scipy opencv-python-headless pillow 'shapely>=2' triangle tiktoken
mkdir -p build/fill-study
g++ -std=c++17 -O3 -fPIC -shared src/brush-gallery/region_fit.cpp -o build/fill-study/region.so
python -m unittest discover -s src/brush-gallery
```

## 设计与实验

[底色与光影分离](SHADING.md) · [复合填色与局部遮挡](LAYERED.md) · [技术设计](DESIGN.md) · [文献调研](LITERATURE.md)

核心交付物是由专用渲染器实时播放的动画工程，支持插画渲染和关键帧间的增量渲染。视频是可选导出。见[共享边界填色与编辑](SHARED.md)、[共享边界实测](TOPOLOGY.md)、[Stroke 与 Fill 定稿及转换实验](PAINT.md)、[彩色重建](COLOR.md)、[共享边界与覆盖式填充调研](FILL.md)及[眨眼交互原型](examples/eye-tween.html)。

从一幅原画出发，保留喜欢的细节，生成不同背景、人物、表情、姿势和穿搭的版本。创作者可以把这些差分发布为一件交互作品。观众能放大查看笔触、点选局部切换版本，也能拖动时间轴，看画面如何从一个版本变到另一个版本。

## Brush 为差分插画带来什么

|产品能力|观众可以怎么体验|
|---|---|
|分辨率无关的矢量展示|放大到眼睛或发丝，画笔路径和宽度按当前倍率重新渲染。清晰度取决于已记录的笔画细节，放大不会补回原图中缺失的信息。|
|逐笔绘制动画|从空白画布看一幅插画逐渐完成，暂停、变速或回看某一笔。展示的是根据成图编排的绘制过程。|
|基于差分的语义分割与交互|比较多次换装、换景中哪些笔画一起变化，结合编辑意图推断衣服、人物或背景的范围。观众点击外套就能浏览不同穿搭，其他区域保持稳定。|
|差分之间的笔画级动画|换装时保留共用笔画，只擦除和重绘变化部分。眨眼时用类似 Flash 的形状补间，让对应的眼睑曲线从睁眼连续过渡到闭眼。两种方式可在同一段动画中组合。|

**动画方向**　把选中的差分当作关键帧。对构图稳定、动作幅度小的片段，复用静止笔画并插值生成中间帧，有望缩短动画制作时间。相对视频生成模型的速度和质量仍需[对照测试](PROCESS.md#差分之间的笔画级动画)。

**当前主线**　原图 → 局部重绘或图生图 → 挑选成图 → 直接拟合色块、软笔并复用线稿 → 比较并复用。场景对象分解和三维资产均为可选项。32 张共享边界填色与编辑已完成，见[三档对照](SHARED.md)和[早期彩色重建](COLOR.md)。差分生成、四层复用、交互分割和动画属于产品规划。

## 线稿子系统

核心是一份**简练、保留笔触信息、面向大模型读写的黑白线稿表示**。每行记录一笔的线宽曲线、绝对起点和相对位移。对象、图层和时间轴通过笔号引用它。能否从这些紧凑文本准确理解和编辑对象，是下一阶段要验证的问题。

## 线稿流程

```text
彩色插画 / 真实照片
         ↓
    艺术线稿生成
         ↓
      线稿清理
         ↓
    黑白线稿 PNG
         ↓
       矢量化
         ↓
   压缩为保留路径与线宽的 .brush
         ↓
    语义分析与理解
         ↓
   基于层次线稿的编辑、展示、绘制与合成
```

已有干净线稿可直接从 PNG 开始。矢量化决定哪些线段接成一笔，语义分析决定哪些笔属于同一个对象。颜色、纹理、背景和时间信息由下游任务分别管理。

## 线稿子系统的下游任务

|任务|希望用户能做什么|
|---|---|
|分块与分层|隐藏带装饰的外套露出衬衫，隐藏人物组合露出完整场景|
|生成绘制动画|为一幅成稿安排先画什么、从哪一端起笔、何时停顿，回放一套合理的绘制过程|
|编辑局部状态|把一只眼睛改成闭合，或改变手中道具的姿态，只重画相关线条|
|制作分层插画|用线稿和对象掩码引导扩散模型，为各对象上色，分别生成远景、中景和前景，保留独立线稿层|
|相邻线稿插值|在两张关键帧间追踪同一角色和部件，处理遮挡与显隐，生成角色运动的中间帧|

## 当前进度

**已完成**　跑通提线、中心线提取、交叉分支配对、估宽、压缩与重绘。B6A 采用保峰谷版，起点保持独立的十进制绝对坐标。八幅样本共 7,100 笔、215,219 字节、147,724 Token（o200k_base）。从图像估出的宽度与笔序无法证明作者实际的压感和下笔次序。

**下一步**　用固定构图的背景替换和服装改色验证四层一致性。现有眼睛笔画标注仅示范局部选笔。对象补全、跨差分图层对应和 PSD 导出尚未端到端验证。

## 从这里开始

- 本地多游戏插画图集（`build/brush-gallery/index.html`） 可同步查看原图、提线、像素清洗与两版笔画重绘，并按笔号查看源码。详见[数据来源与批处理说明](DESIGN.md#多游戏插画批量转写)。
- [文献调研](LITERATURE.md) 按艺术线稿生成、线稿矢量化、绘画过程生成梳理已有方法和输出边界。
- [技术设计、文件规范与实验](DESIGN.md) 收录完整设计、版本取舍、数据来源、实验结果、复现命令和下游接口。可直接跳到[文件规范](DESIGN.md#文件规范)、[定稿实验](DESIGN.md#定稿实验)或[语义分区与主题层次](DESIGN.md#语义分区与主题层次)。

[笔画补间研究、成本对照与渲染微基准](LITERATURE.md#6-差分插画的笔画级补间与成本)
