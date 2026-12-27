# Brush v1 定稿 · Stroke、Fill 与共享着色

后续实验已完成，见[共享边界填色与编辑](SHARED.md)及[32 幅三档交互对照](build/brush-shared/index.html)。

[V4 共享边界实测](TOPOLOGY.md) · [调节笔宽、柔度、透明度和轴线](examples/paint.html) · [共享边界与分层拟合](FILL.md) · [现有 32 张基线](COLOR.md)

绘制命令只有 Stroke 和 Fill。路径、颜色曲线、衰减曲线属于数据，不单独绘制。Soft 保留为编辑器预设。V4 线稿编码冻结。此处定稿的是绘制语义，批量转换器实现其中的常色和线性渐变子集。

[32 张双图元图库](build/brush-gradient/index.html) · [离线包](build/brush-gradient.zip) · [逐图测量](build/brush-gradient/report.json) · [转换器](src/brush-gallery/gradient.py) · [旧版软点对照](build/brush-paint/index.html)

## 决策与依据

[Ciallo 原论文](https://cislab.hkust-gz.edu.cn/media/documents/Ciallo.pdf) 第 3、4 节和图 5、11 分别讨论笔刷与填充。以下是我们的取舍，文件与 Ciallo 不互通。

|作者定义|v1 决定|
|---|---|
|[Vanilla](https://shenciao.github.io/brush-rendering-tutorial/Basics/Vanilla/) 以中心线和半径表达笔触|保留为 Stroke 的硬边默认值，线宽仍按 V4 变化。|
|[Airbrush](https://shenciao.github.io/brush-rendering-tutorial/Airbrush/) 从中轴向边缘透明度衰减|归入 Stroke 的横向衰减预设。单笔默认最大覆盖后合成一次，多笔按序叠加。该约定不模拟反复沉积的物理喷枪。|
|[Stamp](https://shenciao.github.io/brush-rendering-tutorial/Basics/Stamp/) 沿轨迹按间距重复印纹理|v1 不支持纹理印章。独立圆点仍可表示。|
|Vector Fill 在平面图上按位置和顺序查询 Fill Marker 对应的面|保留 Fill。编辑时可用标记选面，播放时保存解析后的有向边环和层序。标记落在错误面会漏色，跨帧不能只存一个种子点。|

**选择规则**　随中轴移动和变宽的色带用 Stroke。需要独立闭合轮廓、孔洞或共享边的区域用 Fill。控制轴只改变面内颜色的效果归 Fill。统一使用局部坐标、源覆盖合成和显式绘制顺序。给同一面加一层渐变仍算一次绘制。可复用已有路径子段，允许无墨边。面积的外轮廓、面内亮带半宽、边缘羽化分别控制。

## PNG 转换与首轮实测

单图从 Lineart Fine 开始，清理稠密纹理，经过 VMV 交点匹配和 B6A 压缩、V4 后过滤。色块阶段将原图白底等比补到 960，采样笔画颜色、局部去线，用旧版同一组量化轮廓。根据最后覆盖的图元估计每个面的可见像素，排除偏离原色过大的样本，重新拟合常色。样本至少 80 个时用秩一回归求一条最能解释 RGB 变化的线性轴，误差下降超过阈值才记录渐变。此策略不需要训练新模型。

固定 32 张，复用原实验的 V4 与清洗缓存，因而包含原有人工保护区。浏览器采用 960 画布，排除补白后逐图算 RGB 指标再取平均。四项结果均含彩色 Stroke。

|画面|PSNR ↑|MAE ↓|
|---|---:|---:|
|旧版纯色|23.209|7.759|
|旧版纯色 + 69,247 个软点|23.531|7.558|
|新底色，关闭线性渐变|23.440|7.135|
|新底色，开启 7,003 个线性渐变|23.459|7.086|

原版工程 JSON 总计 17,887,278 B，新版 16,445,454 B，减少约 8.1%。渐变直接附在面上，31/32 张比新底色提高 PSNR，平均仅增加 0.019 dB。相对旧版带软点的最终画面，10/32 张 PSNR 提高。不能把底色重估的收益算给渐变，也不能由 MAE 变小推断细节一定更好。

**首轮瓶颈**　两版仍有同样的 162,467 个 Fill。先量化再拟合使渐变已经被切开。下一轮应在量化前从 V4 提取候选分界，根据两侧色差排除内部装饰线，再用无墨边补漏接和无描边的色界。在较大连通区域直接比较常色、线性、径向和曲线亮带，只有误差仍显著才切面。共享边、遮挡补全和连续喷枪仍未接入批量拟合。

### 运行

在已有模型与依赖的本地环境执行。单图默认不使用图库专有的手工人脸保护框。输入透明度合成到白底。预览文件须是新路径。

```bash
cd src/brush-gallery
python gradient.py --png input.png --preview preview.html > output.brush.json
# 已经存在同一幅图的 V4.brush 与 clean.png 时可以跳过线稿提取
python gradient.py --png input.png --lines cache_dir > cached.brush.json
# 固定图库，Node 需要 playwright-core，CHROME_PATH 指向 Chromium
python gradient.py
node check-paint.cjs --gradient
python gradient.py --page
```

实验 JSON 中 fill 按数组顺序绘制，每条为 [常色, 几何, 可选线性渐变]。几何为 [x,y,r] 或闭合折线坐标。渐变为 [x0,y0,x1,y1,起色,终色]，轴外端点延拓，关闭渐变回退常色。最后绘制 stroke.b6a 与 stroke.colors。此子集不含原始像素。单图预览 HTML 额外嵌入对照原图。旧版三图元说明保留作对照。


## 实践与论文依据

|来源|已经实现或论证的能力|对我们有用的边界|
|---|---|---|
|[SVG 2 Paint Servers](https://www.w3.org/TR/SVG2/pservers.html) · [Skia 着色器](https://skia.org/docs/user/sksl/)|填充和描边可引用同一个渐变。Skia 可组合着色器。|适合共用着色参数。普通 SVG 线性渐变不会自动沿弯曲路径走。|
|[Illustrator 描边渐变](https://helpx.adobe.com/illustrator/desktop/paint-and-fill/create-and-edit-gradients/apply-gradients-on-stroke.html) · [自由渐变](https://helpx.adobe.com/illustrator/using/gradients.html)|支持沿路径、跨宽度及画面方向的渐变。面内支持点和线控制颜色。|本方案允许纵向颜色与横向衰减相乘，超出单选渐变模式。|
|[Ciallo，SIGGRAPH 2024](https://doi.org/10.1145/3641519.3657418) · [研究代码](https://github.com/ShenCiao/CialloResearch) · [笔刷教程](https://shenciao.github.io/brush-rendering-tutorial/)|同一绘画系统支持普通笔画、印章、喷枪和矢量填充。[可缩放插画](https://shenciao.github.io/brush-rendering-tutorial/gallary/inaba-meguru/)为作者耗时百余小时的手绘作品。|支持把柔边做成笔刷属性。研究仓库更正了原文的等弧长采样表述。本文弧长坐标沿用 V4，不要求渲染顶点等距。|
|[Du 等，TOG 2023](https://doi.org/10.1145/3592128) · [代码](https://github.com/Zhengjun-Du/ImageVectorViaLayerDecomposition)|从已分区的图像拟合半透明线性渐变覆盖层。|可对照区域内渐变拟合。输入分区仍须解决。|
|[Tian 与 Günther，TVCG](https://arxiv.org/abs/2408.09211)|将渐变网格与扩散曲线统一为泊松问题。|提供复杂二维颜色场的后备方案。交互增量渲染要另测求解成本。|

## 几何决定范围，着色决定范围内的外观

- **Stroke** 引用一条开放或闭合路径，宽度函数决定沿途覆盖。单点笔使用径向坐标。沿用 V4 的独立宽度采样，不把颜色绑到每个几何控制点。
- **Fill** 引用有方向的闭合边环，可带孔。边可以是已有路径的子区间，或仅供闭合的无墨边。控制轴与外轮廓分开编辑。面内亮带宽度可以变化，边界只有在编辑几何时才移动。
- **Paint** 共享颜色、透明度、坐标方式及衰减。默认常色、全不透明、硬边，只有非默认属性需要存储。一个面可按顺序叠加几次着色，共用同一范围。每次仍有合成成本，要计入复杂度。

|坐标方式|参数|用途|
|---|---|---|
|常量|单色|墨线、平涂|
|线性|起止点，色标|天空、布料大范围明暗|
|径向|中心、两根半轴，色标|圆点、腮红、偏心高光可移动中心|
|沿曲线|轴线、沿程颜色与透明度、半宽、横向衰减|弯曲发丝高光、喷枪、面内反光带|
|距边界|到指定边段的内侧距离、羽化宽度|沿下颌或衣摆的柔和阴影，避免影响其他边|

前四种优先。距边界适合处理控制轴与外边缘不平行的情况。固定控制轴只能有限地表达二维颜色场，例如同一投影位置的两个独立光斑需要两个径向项，或更通用的着色方式。

### 沿曲线的共用公式

令 s 为归一化弧长，d 为有符号法向距离，r(s) 为局部半宽。对零宽处直接返回零覆盖。取 v = d / r(s)。

    color = C(s)
    alpha = coverage × A(s) × H(v)

C 控制纵向颜色，A 控制纵向不透明度，H 控制横截面。H 可以是硬边、平滑衰减或左右不对称曲线，也可以独立增加横向色标。Stroke 的 coverage 由扫掠范围与抗锯齿决定，Fill 由围面裁剪决定。面内渐变带在 |v| 超过 1 时贡献为零，底色仍然可见。示例用圆弧解析坐标，两侧共用同一函数。实际自交笔画需明确重叠行为，例如同一笔取最大覆盖后只合成一次，喷枪累积另设选项。透明颜色插值建议使用预乘 alpha 并注明色彩空间。

### 与当前工程的衔接

当前 [paint.html](src/brush-gallery/paint.html) 已用九个径向色标画 Soft 点。将每个点视为圆形 Fill，共用一个径向衰减预设，保留原色标舍入、范围和绘制顺序，便可表达原效果。单点 Stroke 与圆形 Fill 等价时，导入器只选一种规范形式。仅改类型仍有 69,247 个点。

目前 [renderer.js](src/brush-gallery/renderer.js) 将长笔分块并加圆端，半透明时可能重复着色。普通 Canvas2D 渐变可先处理直轴和椭圆。弯曲亮带可用携带弧长与横坐标的带状网格，先处理重叠覆盖，再合成颜色。共享曲线变化时更新受影响的笔画、面和轴线。

### 从原图反推

先在共享边界内拟合常色，再试线性、径向和沿曲线候选。狭长残差先检查是否来自边缘错位，只有连续亮带才拟合中心线和宽度。单张图中颜色和透明度往往有多解，优先固定底色和覆盖色再拟合透明度。比较实际重建误差与新增字节、控制点和绘制次数。固定 32 张对照原基线，分别统计微小面、独立控制轴、透明叠画次数、缩放接缝和移动轮廓后的漏色。首轮实测见上文。
