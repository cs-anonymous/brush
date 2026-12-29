# 底色、阴影和高光

[文档目录](../README.md) · [当前工作流](../studio.md) · [遮挡设计草案](../design/occlusion.md)

先看分解假设和模型可用性，再比较四层版本、共边平滑和局部柔光。当前评测单独列在[工作流](../studio.md#results)。

> 历史记录 · 旧版的「当前」「定稿」仅指当时的阶段。标注「本地」的文件需要实验缓存，仓库不随附。

- [先恢复底色，再把阴影和高光作为覆盖层](#shading) · `SHADING.md`
- [Workflow-Aware 四层分解的代码与权重](#workflow-release) · `WORKFLOW-RELEASE.md`
- [四层矢量插画](#light) · `LIGHT.md`
- [平滑线稿、共享曲线与复合 Fill](#fair) · `FAIR.md`
- [笔画交叉换接与局部柔光](#refined) · `REFINED.md`

---

<a id="shading"></a>

## 先恢复底色，再把阴影和高光作为覆盖层

[Workflow-Aware 官方代码与权重核查、作者联系草稿](#workflow-release)

单图交互对照（本地 `build/brush-albedo/index.html`） · 边缘统计（本地 `build/brush-albedo/edges.json`） · [上轮 32 幅实验](fill.md#layered) · [文献条目](../research/fill.bib) · [相关论文条目](../research/process.bib)

截至 2026-12-27，最值得结合的两条路线是**动漫插画的底色与明暗分离**和**指定混合模式的图层反解**。前者解决在哪里分开两个材质，后者解决一个材质内部需要几层阴影、高光，如何在换色时保留它们。

### 为什么上一版容易沿阴影切开

精简版先按成图颜色变化构造候选分界，上一轮复合填色再从 17,771 个已有面里寻找同色组。分组时限制了代表色距离。比如一件白衬衣的深紫色投影会和白色受光面相差很远，深紫色和邻近的紫色裙子反而比较接近。此时依赖成品色差容易同时切错衣袖、连错裙子。后续调节分组阈值无法可靠恢复衣袖的完整范围。

这里至少有三种边界，可能重合，也可以彼此独立。

|观察到的边|底色层如何处理|上层如何处理|
|---|---|---|
|衣袖外轮廓、领口和不同色布料拼接处|建立底色范围，优先引用已有 V4 子曲线|按底色范围裁剪光影|
|衣褶的装饰线|一片底色可以从其下方通过|保留 Stroke，按需要另加折痕阴影|
|发丝投在额头上的阴影边缘|额头底色跨过投影，不能从这里切断|投影有自己的形状，随发丝和光向调整，裁剪在受影面上|

底色应覆盖该材质可见的完整支撑范围。底色不一定是图中出现最多或最亮的颜色。若要移开实物前景、露出从未可见的背景，还需要[遮挡补全](fill.md#fill)。关闭投影和移开发丝是两个不同的操作。

### 直接相关的研究和实现

|优先级与资料|研究解决的问题|能借用的部分及限制|
|---|---|---|
|1 · [Ma 等，Separating Shading and Reflectance From Cartoon Illustrations，TVCG 2024](https://doi.org/10.1109/TVCG.2023.3239364) · ma2024cartoon|作者明确将人工明暗对分割、深度估计及重新打光的干扰作为动机。使用两个子网络分离卡通插画的原色与明暗。|最直接对应底色分区的前处理。论文 2023 年在线、2024 年卷期。本次核对公开摘要和[作者目录](https://moeka.me/research/)，未核实到可下载权重。没有证据表明它能独立拆出多层高光和阴影。|
|2 · [Zhang 等，Workflow-Aware Structured Layer Decomposition，2026 预印本](https://arxiv.org/html/2603.14925v2) · zhang2026workflow|在 Qwen-Image-Layered 上加入功能层标识和分层监督，输出线稿、平涂、阴影、高光。附录 A 把平涂定义成可独立换色的像素蒙版。图 5 讨论明暗交界被错误提成线条。|最接近插画师的工作流。45 组精修训练样本和 108 张生成测试图，主要针对单角色。四个功能层没有区分一影、二影等多个子层。图 9 和附录图 10 讨论混合模式，训练主要关注 Normal 阴影。[项目仓库](https://github.com/zty0304/Anime-layers)与 [Releases](https://github.com/zty0304/Anime-layers/releases) 未见推理代码和微调权重，[HF 论文页](https://huggingface.co/papers/2603.14925)未关联模型。|
|3 · [Koyama 与 Goto，Decomposing Images into Layers with Advanced Color Blending，Pacific Graphics 2018](https://koyama.xyz/project/color_unblending/download/preprint.pdf) · koyama2018unblending|给每层指定颜色分布、混合模式和顺序，反求半透明层。图 3 展示同一输入的不同可行分解，图 7 演示替换环境光，图 9 把头发、皮肤分别拆层后补笔。|最适合多层覆盖。[作者源码](https://github.com/yuki-koyama/unblending)提供 C++ 库、CLI、GUI 和 Docker 构建说明，无需神经权重。[LayerInfos](https://github.com/yuki-koyama/unblending/blob/master/LayerInfos.md) 按从底到顶配置 Normal、Multiply、Screen、Overlay 等模式。需要指定配置，不能自动认出皮肤或衣服。作者列出 LGPLv3 与商业双许可。|
|4 · [Horita 等，Fast Nonlinear Image Unblending，WACV 2022](https://doi.org/10.1109/WACV51458.2022.00325) · horita2022unblending|给定调色板与混合模式，用神经网络预测可单独编辑的透明度层，加速非线性拆层。|若优化求解过慢可参考。仍依赖给定的调色板和模式，本次未核实到可直接推理的官方权重。|
|5 · [Du 等，Image Vectorization and Editing via Linear Gradient Layer Decomposition，TOG 2023](https://doi.org/10.1145/3592128) · du2023gradient|在已分区的图像中寻找不透明与半透明线性渐变层的组合。|[有源码和十组样例](https://github.com/Zhengjun-Du/ImageVectorViaLayerDecomposition)。适合用 Fill 表达已经分离的覆盖层，输入分区质量仍是前提。|
|跟踪 · [Ou 等，Cartoon Animation Shading Removal](https://doi.org/10.1007/978-3-032-22261-9_5) · ou2026removal|同一团队延伸到卡通动画去明暗。[作者目录](https://moeka.me/research/)列 CGI 2025，Springer 论文集 2026 年出版。|本次只核实书目信息，出版社全文未能访问。不能据此断言用了何种时序约束或有预训练模型。|

#### 可以立即做对照的工程

- [LayerDivider](https://github.com/mattyamonaca/layerdivider) 能按 RGB 聚类、CIEDE2000 合并、平滑后估计底色，用原图与底色的差构造效果层。可导出含滤色、正片叠底、加减等模式的 PSD。适合检验输出形式。底色仍受成品颜色聚类影响，可能重现我们遇到的边界问题。
- [Marigold IID Lighting](https://huggingface.co/prs-eth/marigold-iid-lighting-v1-1) 有公开权重。输入 sRGB，输出线性空间的反照率、漫反射光照与非漫反射残差，遵循 I = A × S + R。HyperSim 物理反照率可作为候选底色。动漫手绘的腮红、轮廓光和夸张高光未必符合物理模型，R 也不能直接当作高光层。
- [FlatMagic，CHI 2022](https://doi.org/10.1145/3491102.3502075) 与 [ShadowMagic，UIST 2024](https://doi.org/10.1145/3654777.3676332) 研究创作者如何分别规划平涂和投影，支持把错误底色边界和错误投影边界作为两种不同的编辑操作。它们从创作侧辅助上色。
- [See-through](https://github.com/shitagaki-lab/see-through) 针对可独立移动的部件分层。若问题是袖子上的暗部被当成另一块布，优先解耦底色和光影即可。

### 图 7 的单样例检查

交互页（本地 `build/brush-albedo/index.html`）可切换平涂、阴影、高光、线稿和作者的重合成图。图片来自 Zhang 等论文图 7 的 Ours 行，源图与分层图均由作者提供。页面按普通透明度从下到上叠加平涂、阴影、高光、线稿。PDF 中的有损编码、透明度和合成顺序会导致与论文重合成图有偏差。未运行作者模型，也未在图库上评测上述外部工具。

检查只使用同一组对齐的图层。关闭线稿，比较平涂 B 与合成色 B + 阴影 + 高光。用平涂透明度大于 0.95 且向内腐蚀 3 px 的区域排除剪影边界。RGB 经 5 × 5 高斯平滑，σ = 1，计算 Canny 边缘。若合成图边缘的 5 × 5 邻域内没有平涂边缘，记为未匹配。

|阈值|平涂边缘像素|加阴影|再加高光|合成边缘中未匹配比例|
|---|---:|---:|---:|---:|
|20 / 40|20,377|40,434|42,240|54.22%|
|30 / 60|15,682|32,346|32,899|55.35%|
|40 / 80|14,617|25,278|25,876|49.12%|
|60 / 120|10,266|18,330|18,249|49.79%|

多数新增边缘在叠加阴影时已经出现。这个指标反映边缘候选如何随明暗变化，包含边缘偏移、压缩伪影和检测阈值的影响。它无法估计真实逻辑分区的错误率，也不能外推为 32 幅图库的结论。

本轮修正了 [paper_input.py](../../src/brush-gallery/paper_input.py) 对 PDF 图 7 四通道 Pixmap 的读取，先由 MuPDF 处理黑色 Matte 并去除额外通道，再附加 PDF 中的独立软蒙版。旧缓存颜色错位，修正后六张图的 alpha 均逐像素不变，原有 alpha 线稿及固定图库结果不受影响。复现需已有 arXiv:2603.14925v2 的 PDF。

```bash
cd src/brush-gallery
python - <<'PY'
import fitz
from paper_input import extract
from shading_probe import paper, run, dest
with fitz.open(dest / 'workflow.pdf') as pdf:
    extract(pdf, paper)
run()
PY
```

### 建议的 Brush 工程路线

第一阶段预测平涂候选，用 V4 作软约束。优先保留去光影后仍存在的材质边与可信轮廓。若原图有强边而底色候选上无边，把它保留给明暗层。既允许无墨材质边，也允许内部装饰性 Stroke。相同底色但需要独立编辑的两个对象仍可有不同蒙版。

第二阶段固定底色范围，在其内比较少量可解释的层栈。以一块袖子为例，先画完整底色，再试大范围柔暗、硬边折痕阴影、局部高光。每一层都可省略，可有独立的 Stroke 或 Fill，也可共享同一裁剪蒙版。跨衣袖和皮肤的同一投影可共用轮廓，按受影材质分别定色。正片叠底适合保留底纹，滤色适合提亮。还要保留 Normal 覆盖以处理手绘色偏和不透明色块。按实际混合模式反求每层参数，避免把已有 Normal 图层直接换成 Multiply 后重复压暗。

第三阶段把拟合出的连续透明度场转换为少量硬边 Fill、渐变 Fill 或柔边 Stroke。用可见重建误差、层数、独立路径长度与控制点数共同控制复杂度。多个 Multiply 层可等效合成一张乘数图，单张 RGB 一般不能唯一决定一影和二影。只有在轮廓、柔度、编辑用途确实不同的地方，才有理由保存成不同层。

最有辨别力的验收是换色与关灯。对同一批 32 幅固定 V4，比较当前精简版、LayerDivider、反照率引导、少量人工指定底色加 unblending 的方案。先用原画师分层样本或已知底色的合成例标记材质边、纯明暗边、跨阴影同材质点对及不同材质同色点对。记录材质边召回、纯明暗边误切率、点对同组准确率、换色漏改和越界面积。关掉阴影后底色应完整，换衣服颜色后阴影形状应稳定，开回所有层再衡量重建质量。这些是待做的实验。

---

<a id="workflow-release"></a>

## Workflow-Aware 四层分解的代码与权重

2026-12-27 核查。已找到作者的展示仓库，尚未找到可公开验证的推理实现或训练好的四层模型。暂缓用该模型跑 32 张样例。当前对照页里的论文图片来自 PDF。

### 论文链接和实际仓库

- [论文 v2](https://arxiv.org/html/2603.14925v2)、[第一作者的论文列表](https://zty0304.github.io/publications/)和[主页配置文件](https://github.com/zty0304/zty0304.github.io/blob/main/pages/publications/publications.yaml)均指向 [Anime-layer-decomposition](https://github.com/zty0304/Anime-layer-decomposition)。匿名访问返回 404，原因未知。
- [同一作者的 Anime-layers](https://github.com/zty0304/Anime-layers) 对应[项目展示页](https://zty0304.github.io/Anime-layers/)。[README 源文件](https://github.com/zty0304/Anime-layers/blob/bcd2203ee314dd3179bb67dd22013757f3f49275/README.md?plain=1#L16-L25) 将旧地址注释掉，Demo Coming Soon 链接指向 `#`。唯一的模型链接是 Qwen 基座。
- [公开历史](https://github.com/zty0304/Anime-layers/commits/main/)截至 2026-04-04 的 `bcd2203`，仅见 main。25 次提交累计涉及 README.md、index.html 和 6 张 PNG。逐次核对两份文本的变更，没有发现额外下载地址。未见公开的 tag、[Release](https://github.com/zty0304/Anime-layers/releases)、fork 或提供下载地址的 issue。

### 交叉核查

|范围|核查结果|
|---|---|
|[第一作者的公开仓库](https://github.com/zty0304?tab=repositories)|逐个检查其余四个仓库的文件树。FlowLines 的训练和推理程序处理头发流线，FlowLines-web 为展示站，SGDraw 为场景图绘画，个人主页只提供论文信息、链接和配图。|
|[合作者主页](https://www.jaist.ac.jp/~xie/)和 [Live2D](https://github.com/Live2D)|未找到指向本论文推理包的发布入口。|
|[GitHub 标题检索](https://github.com/search?q=%22Workflow-Aware+Structured+Layer+Decomposition%22+in%3Areadme&type=repositories)|两个命中分别为作者展示仓库和 [Awesome 列表](https://github.com/ryugo417/Awesome-Layered-Visual-Generation)。后者重复旧链接。另查仓库名、论文编号、提示词片段、LSE、Qwen 与四层名称组合，以及 issue 和提交信息，未找到可验证的复现。|
|[Hugging Face 论文页](https://huggingface.co/papers/2603.14925)|关联模型、数据集、Space 均为 0。另查作者账号、项目名、全文和 [Qwen 基座适配器](https://huggingface.co/api/models?filter=base_model:adapter:Qwen/Qwen-Image-Layered)，未发现可确认属于论文的权重。|

GitHub 全站代码搜索和 grep.app 受到访问限制。ModelScope 只完成外部站点检索，未能从站内接口验证。无法排除未被索引、改名或需要授权的发布。

### 获得推理版本需要什么

论文 §4.1–4.2 在 Qwen-Image-Layered 上增加了可学习的四层语义嵌入和 LoRA。附录图 14 显示，直接给基座指定四层提示词仍会出现层序混乱。优先索取带这两部分参数的完整推理包，或对应增量权重和加载代码。拿到后先用一张图核对线稿、平涂、高光、阴影的顺序、透明度和混合方式，确认平涂能跨越阴影连续换色，再批量验证。

#### 给第一作者的邮件草稿（未发送）

[Tianyu Zhang 的公开联系方式](https://zty0304.github.io/) · kusurizhang@gmail.com

**Inference release for Workflow-Aware Structured Layer Decomposition (arXiv 2603.14925)**

Dear Tianyu Zhang,

I’m working on an illustration editor and would like to evaluate your four-layer decomposition on 32 illustrations. In particular, I’d like to test whether the flat color layer lets us recolor a region while preserving its shadows and highlights.

The GitHub link in the paper currently returns 404. I found your Anime-layers project page, but could not locate the inference files. Is there an updated repository or an expected release date?

If a public release is still pending, would you be willing to share an inference script and checkpoint for evaluation, including the LoRA and learned layer semantic embeddings? A hosted demo would also help. I don’t need the training PSDs. Please let me know what usage terms apply.

Thank you for your time.

Best regards,

[Your name]

---

<a id="light"></a>

## 四层矢量插画

后续版本见[平滑线稿、共享曲线与复合 Fill](#fair)及新旧版放大对照（本地 `build/brush-fair/index.html`）。

本地查看器（本地 `build/brush-light/index.html`） · 离线查看器与素材（本地 `build/brush-light.zip`） · 纯矢量工程包（本地 `build/brush-light-projects.zip`） · [逐图指标](../../metrics/brush-light.csv) · [提线与底色实验](extraction.md#extraction)

固定 32 张插画，每张提供两档光影。绘制命令沿用 [Brush v1](fill.md#paint) 的 Stroke 和 Fill。Lineart 用 B6A 变宽笔画，Flat、Shadow、Highlight 分别用三组 Fill。工程内只保存笔画、节点、边、环和着色参数。画师的真实分层未知，这里用可独立调节的覆盖层近似画面。

### 怎样检查

完整解压离线包，浏览器打开 index.html。左栏显示对齐后的参考图，标注源文件尺寸及大小。中栏可以单看任一层，右栏显示四层合成和初始工程大小。后两栏每次放大都根据矢量数据重绘。点击标题放大单栏，滚轮缩放，拖动平移，左右键换图。

- 第 4 张《绝区零》9246148。中栏选 Shadow，右栏把阴影拉到零。看脸颊、头发和白袖之间的大范围投影。切换回 Flat，点击头发改色，再逐步调回阴影。
- 第 3 张《原神》8659492。点击「面部」，在两档之间切换，比较虹膜、额头三角和腮红。额头标记在底色中缺失，光影补回了部分形状，关灯时标记会受影响。
- 第 16 张《明日方舟：终末地》8755417。切换线稿和高光，观察浅色发丝和眼中反光。放大能看到压感和部分折线边界，细发丝仍有合并，脸颊柔光有色带。

单看线稿时用黑墨，合成时恢复逐笔颜色。阴影和高光单独显示时分别垫浅灰和深灰。点击中栏的面可以换成纯色，保留原透明度，合成图同步更新。导出含改色结果的完整工程。图层开关、强度滑块、观察底色和缩放属于预览设置。切图或切档会重置编辑。

### 生成方法

1. 在 1024 方框中使用 JKLinenet 线稿，经 VMV 中心线和交点配对、B6A 保峰谷压缩、V4 笔画后过滤。保持原有面部保护框。这里直接使用 JKL 灰度图，跳过 Fine 专用的纹理抑制。原有图库和 V4 文件不变。
2. 把原图与 Marigold IID Lighting 补色版对齐到 960 画布。按笔画采色，局部去除原图细暗线得到目标 T。沿笔画和画框构建一次[约束三角网](fill.md#shared)，去线图提供无墨边候选。在这张网格上对补色版按 60,000 档分区，拟合常色或线性渐变，求每个像素中心的底色预测 B。
3. 在 0–255 编码 RGB 上计算 D = T − B。用 0.299、0.587、0.114 加权得到亮度差 Y。阴影分量为 D × clamp(0.5 − Y/8, 0, 1)，其余作为高光。保留三通道差值，让冷色投影和暖色反光有各自的颜色。各层独立求区域，聚类信号分别为 42 减阴影分量和 42 加高光分量，截断到字节范围。着色拟合使用完整浮点差值。
4. 对每个候选区域估计透明度 a 和颜色 C，使 a × (C − B) 接近该层目标差值。对常色和单轴渐变分别求解，比较残差、透明度惩罚和新增参数成本。优先选可以透出底色的解，丢弃收益低的面。每个渐变两端共用同一透明度。两层都以 B 为参照独立拟合，交叠处顺序合成会产生额外误差。
5. 以三组区域编号的组合切出公共边表，在每层内部抵消同区域的正反边，拼回闭环和孔洞。一块底色可以被多道阴影穿过，仍然一次选中。光影可以跨底色，也可直接引用底色边及原笔子段。简化只对共享边做一次。两档的底色分区和颜色相同，联合切边位置不同，抗锯齿边缘会有微小差别。

#### 文件约定

沿用[共享边界布局](fill.md#shared)，顶层保留 stroke、fill、nodes、edges、grid、size、version，增加 shadow 和 highlight 两个同构的 Fill 数组。box 是有效画框的左、上、右、下坐标。每个 Fill 为 [常色, 有向边环数组, 可选渐变]。底色使用 #RRGGBB，光影使用 #RRGGBBAA。渐变为 [x0,y0,x1,y1,起色,终色]。环按奇偶规则填充。按底色、阴影、高光、彩色线稿顺序进行普通源覆盖合成。使用项目内 Canvas2D 引擎，尚未对接 Ciallo 或 PSD。

### 同一批 32 张的浏览器结果

在 Chrome 中从工程原生重绘至 960 方框，排除补白，比较 RGB 通道，逐幅等权平均。面数和字节求和。工程大小按浏览器导出的未压缩 JSON 计，排除对照图和查看器。

|方案|线稿笔数|底色面|阴影面|高光面|PSNR ↑|MAE ↓|工程总字节|
|---|---:|---:|---:|---:|---:|---:|---:|
|[上一版复合填色](fill.md#layered)|24,705|17,156 次可见填充|—|—|24.162|6.910|10,647,996|
|精简光影 60,000|14,555|11,103|9,398|8,345|23.934|8.319|19,403,327|
|精细光影 30,000|14,555|11,103|17,238|15,035|24.283|7.576|22,955,841|

精简档比精细档少 45.0% 的光影面，PSNR 低 0.35 dB。选择它作为默认编辑档。精细档在 32 张上的 PSNR 均较精简档高。与上一版直接按成图拟合相比，四层独立编辑需要额外存储，新旧版本提线也不同，不能把整体差异单独归因于分层。

|精简档合成内容|PSNR ↑|MAE ↓|
|---|---:|---:|
|底色与线稿|16.227|30.841|
|底色、阴影与线稿|20.948|13.734|
|底色、阴影与高光，隐藏线稿|21.781|10.017|
|完整四层|23.934|8.319|

精简档 195,167 条底色边中，100,693 条还被光影层引用，按边数为 51.6%，未按长度加权。17,743 个光影面中有 6,428 个渐变，419 个完全不透明。局部改底色时，完全不透明部分会遮住修改。高光也会吸收底色缺失的装饰和去线误差。合成指标只衡量还原度，无法证明分层正确。适合下一轮检查的是关灯后仍应保留的图案，以及换发色后不应残留的大面积旧发色。

### 复现

在 Brush 仓库根目录，先准备[固定图库与 VMV 依赖](../format/b6a.md)、[共享边求解器](product.md#填色测试)、[JKL 和 corrected 缓存](extraction.md#extraction)。浏览器测试使用装有 Playwright 的 Python，默认 Chrome 路径为 /usr/bin/google-chrome，可设置 CHROME_PATH。Triangle 授权见 [SHARED.md](fill.md#shared)。

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export PYTHONPATH=build/fill-study/deps
python src/brush-gallery/light_strokes.py
python src/brush-gallery/light_layers.py --penalty 60000
python src/brush-gallery/light_layers.py --penalty 30000
python -m unittest discover -s src/brush-gallery
build/extract/env/bin/python src/brush-gallery/check_light.py
python src/brush-gallery/light_layers.py --zip
```

前面三个转换命令末尾可追加样例编号。页面以精简档为入口，可用 --page 重新生成。浏览器检查覆盖逐图逐档四个图层、改色、复原、放大及四种合成指标。纯矢量包内的 60000 和 30000 分别包含每张图的 .brush.json，ink 保存单独的 .brush 线稿。

[线稿转换](../../src/brush-gallery/light_strokes.py) · [四层拟合](../../src/brush-gallery/light_layers.py) · [查看器](../../src/brush-gallery/light.html) · [浏览器检查](../../src/brush-gallery/check_light.py) · [合成用例](../../src/brush-gallery/test_light.py)

---

<a id="fair"></a>

## 平滑线稿、共享曲线与复合 Fill

后续版本见[笔画交叉换接与局部柔光](#refined)及三档对照（本地 `build/brush-refined/index.html`）。

32 张交互对照（本地 `build/brush-fair/index.html`） · 局部放大（本地 `build/brush-fair/comparison.jpg`） · 离线查看器（本地 `build/brush-fair.zip`） · 纯矢量工程（本地 `build/brush-fair-projects.zip`） · [几何指标](../../metrics/brush-fair-geometry.csv) · [重绘指标](../../metrics/brush-fair.csv)

这轮沿用[四层实验](#light)的 JKL、VMV 配对和补色版底色，在原精简档旁增加一版。线稿继续用 B6A，四层共用一张边表，绘制图元仍为 Stroke 和 Fill。旧工程保留在 build/brush-light。

### 检查方法

- 第 4 张《绝区零》9246148，中栏选线稿，放大到 700% 检查刘海、眼睛和手指交界。切换新旧版保留缩放位置。也可看第 16 张 8755417 的睫毛。
- 第 3 张《原神》8659492，选底色并放大右眼。勾选「中图叠线」检查轮廓。勾选「显示共边」时，青色表示当前层引用的原笔，橙色表示当前层使用的底色无墨边。切换到阴影或高光，同样的颜色可以用来检查它们是否沿用了已有边界。
- 点击中栏选笔或选面，可改颜色、不透明度、启用或关闭渐变、调整首尾色，选笔还可缩放该笔整体宽度。右栏预览合成结果。导出保留编辑，预览开关和全局光影强度不写入工程。切图、切版前要先导出需要保留的修改。

### 32 张对照

两版均在同一个 Chrome 查看器中渲染。除特别标注外为逐图平均值。几何长度在 960 方框中估算，排除外框，同一条边在对应分母中只计一次。

|指标|原精简档|平滑共边|
|---|---:|---:|
|笔画总数|14,555|14,555|
|B6A 几何锚点总数|112,762|95,197|
|接近其他笔画处的平均转角|5.25°|2.95°|
|底色内边沿用笔画的长度比例|33.0%|66.8%|
|光影内边沿用笔画或底色边的长度比例|41.3%|54.6%|
|Flat Fill / 图|347.0|86.4|
|Flat 闭环 / 图，包含孔|358.4|246.1|
|Shadow Fill / 图|293.7|198.5|
|Highlight Fill / 图|260.8|142.7|
|光影闭环 / 图，包含孔|580.6|372.6|
|未压缩 JSON / 图|592.1 KiB|265.0 KiB|
|完整合成 PSNR|23.94 dB|23.41 dB|
|完整合成 MAE|8.32|8.99|

每张的底色编辑单元为 20 到 155 个。一个 Fill 允许多个分离的外环和孔，近色区域一次改色。若统计每一个连通色块，数量可能超过 200。例子 6262764 有 155 个底色 Fill 和 714 个闭环。颜色近似也可能把不同物件绑定。旧版中独立的线稿仍保留，改变底色不会删除笔画。

32 张图的接近处转角均下降，两项共边比例均上升。光影共享边的绝对长度从约 70.1 万降到 65.2 万画布单位，同期总边长从 169.6 万降到 119.3 万。新增的复用约束和删掉短边都会改变比例。底色直接沿用笔画的长度从 32.3 万增加到 45.0 万。光影沿用底色无墨边的长度从 27.6 万减至 12.5 万，仍有很多独立的明暗分界。

### 线稿如何变平滑

自然三次样条穿过 B6A 锚点，每段可等价转换成三次 Bézier。原锚点在交叉处偏移时，精确插值会把偏移也画出来。沿原笔弧长约每像素采样，在 2.4 px 内找到其他笔画，用较宽的高斯窗口估计长程走向。遇到持续急转角时降低平滑强度。固定首尾并逐段检查四分之一像素量化后的曲线，在误差峰处增加锚点。先试 0.48 px，再试 0.70 px，锚点变多时保留原笔。32 图核验了逐笔端点、压力编码、锚点上限和编解码往返。

转角按原笔的邻近掩码，在相同归一化弧长位置取前后各约 2 px 的方向夹角。每图位置偏移的 95 分位数再平均约 1.00 px。该掩码也包含平行近邻。转角能描述局部弯折，不能判定交叉是否正确。这里沿用旧版 VMV 的分支配对，错误的连接、极短笔和部分密集睫毛仍会产生尖角或小圈。

### 如何限制 Fill 边界与控制点

1. 底色初分区采用 82,000 的合并代价。用三角形对偶图上的局部图割调整标签，每次考虑边界附近六轮扩展的邻域。代价包括偏离原分区的面积和边界长度。沿墨线的单位长度代价降到普通边的 2.5%。过小的区域提高移动代价，减少丢失小图案。约束是软性的，允许跨装饰线。
2. 对调整后区域的平均颜色在 CIELAB 空间做完全链接聚类，距离阈值 4.2。超过 155 色时按类数截断。每类重新联合拟合一次纯色或线性渐变，同类内部邻边抵消。光影分区采用 109,000 的合并代价，先标记已有底色边，图割时再将沿底色边的长度代价降至 4.5%。
3. 有墨边引用笔号与弧长区间。虚拟边只在全局边表中拟合一次，两侧反向引用。对无墨折线用 1.35 px 的简化容差提出锚点，内点单次位移至多 0.95 px，两侧手柄根据共用切向和弦长生成。以每段 16 个采样间隔检查自交、与其他边的交叉及 2.1 px 的离散 Hausdorff 距离。失败后降低容差与位移重试，仍不通过就保留折线。几何检查基于采样，不保证任意缩放下无交叉。
4. 最终 56,390 条边引用原笔，37,705 条是直线，16,183 条是三次 Bézier 链，4,854 条保留折线。无墨边内部锚点或折点从 143,776 个降至 47,582 个，另存 102,106 个由切线计算的手柄。锚点减少，算上手柄后内部坐标总数略增。平滑效果依赖共用切向和位置约束。

### 着色与文件

在[四层布局](#light)基础上增加无墨曲线边 [起点号,终点号,"C",坐标数组]。数组依次保存第一手柄、第二手柄、段终点，最后一个终点复用节点表，坐标单位为 1/grid。反向使用时连同手柄一起逆序。旧版只理解直线、折线与笔画子段的查看器需更新。

Stroke 自动保留独立的变宽曲线和逐笔颜色。选笔后修改的宽度倍率与渐变轴记录于 stroke.style 的对应笔号下，颜色含透明度。宽度倍率作用于整条压力曲线，原始 B6A 不变。Fill 可使用纯色或线性渐变，数组从第 5 项起存等间隔色标，颜色可带透明度。新增渐变默认沿较长的画布轴。这里的 Stroke 渐变沿画布轴，不跟随笔势转弯。

底色有 1,752 个两色标渐变。光影在固定透明度下反解着色目标，尝试三色标与五色标，仅保留误差改善足够的方案。共 6,131 个光影渐变，其中 3,889 个使用三或五色标。当前查看器可改首尾色，保留中间色标。径向渐变、羽化边缘和沿笔势变化的透明度尚未接入。粉发样例的腮红仍有色带。精简化降低了合成像素还原度，需要同时看单层和完整画面。

### 复现

先完成[四层实验](#light)的精简档与图库，保留原始 V4、corrected 和 region.so。使用原有依赖以及 g++。以下命令从 Brush 仓库根目录执行。

```bash
export PYTHONPATH=build/fill-study/deps OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python src/brush-gallery/fair_layers.py
python src/brush-gallery/fair_edges.py
build/extract/env/bin/python src/brush-gallery/check_light.py --fair
python src/brush-gallery/fair_edges.py --zip
python -m unittest discover -s src/brush-gallery
```

[线稿拟合](../../src/brush-gallery/fair_ink.py) · [局部图割](../../src/brush-gallery/snap.cpp) · [分层与渐变](../../src/brush-gallery/fair_layers.py) · [曲线与指标](../../src/brush-gallery/fair_edges.py) · [查看器](../../src/brush-gallery/light.html) · [测试](../../src/brush-gallery/test_fair.py)

---

<a id="refined"></a>

## 笔画交叉换接与局部柔光

32 张三档交互对照（本地 `build/brush-refined/index.html`） · 放大对照（本地 `build/brush-refined/comparison.jpg`） · 离线查看器（本地 `build/brush-refined.zip`） · 纯矢量工程（本地 `build/brush-refined-projects.zip`） · [逐图指标](../../metrics/brush-refined.csv) · [逐接点记录](../../metrics/brush-junctions.csv)

在[平滑共边版](#fair)上继续保留 B6A、Stroke、Fill 和四层顺序。改动分两步。首先重新判断哪些分支可以连续画成一笔，按新笔号重新求共享边与着色。然后固定所有几何，用局部羽化和裁剪到已有底色范围的径向 Fill 修正光影。生成工程不嵌入图像。渲染时 Canvas2D 根据当前视口生成临时缓冲区，执行滤镜和合成。

### 怎么看

完整解压后直接打开 index.html。三档分别是上版、仅换接、换接与柔光。切换时保留视口和当前接点，复原编辑和光影开关。要保存修改，请先导出工程。

- 第 4 张 9246148，点「定位接点」，在上版和仅换接之间切换。中栏以两种颜色标识接点前后的分支归属。第一个例子里旧笔在发丝交界处折返，新笔沿着上下方向穿过。颜色只标识各自工程内的笔号。取消「标出换接」可检查实际黑线。第 16 张 8755417 的睫毛更密集，仍有小圈和粘连。
- 第 3 张 8659492，点「面部」，检查腮红、鼻尖及下巴。选择新版后分别切换「柔边」和「径向光影」。第 16 张的部分红晕留在底色，仍能看到轮廓。
- 新版的「编辑光斑」可选中单个阴影或高光，拖动中栏光斑，调整半径、方向、颜色与透明度。每项都被裁剪到原来的底色范围，移出该范围会消失。复原后恢复自动拟合。单个光斑编辑会写入导出工程，全局开关和强度只用于预览。中栏 Fill 计数仅计独立边环集合，另列径向填充次数。

### 1. 重新判断笔画连接

1. 在 960 画布按约 1 px 等弧长采样，枚举相距 1.65 px 内的笔画对。排除长时间贴合、多处接触和不足以估计切向的短臂。每笔最多参加一次修改。分支数量由笔画是否在接点终止决定。
2. 两个端点仅在距离小于 1.15 px、转角小于 16° 且线宽相容时续接。对三臂和四臂分别枚举三种配对。以约 6 和 11 px 两个尺度估计切向，按 0.6 和 0.4 加权，另加线宽对数比代价。候选与次优方案的分差要超过 20，最差转角小于 41°，相对原配对的平均转角下降超过 29°。
3. 在接点前后约 3 px 用三次曲线桥接，未穿过的分支尽量停在接点。只对变动的笔重拟几何与压感。重新解码 B6A 后检查双向位置偏移、宽度、接点连通和实测转角。用四倍采样的覆盖率与 JKL 线稿比较，两端续接和换接的局部误差增加分别不能超过 1.25 和 2.5 个等效墨像素。重建底色与光影，防止边表引用旧笔号。
4. 32 幅中接受 206 次端点续接、120 次 T 形换接。总笔数从 14,555 降到 14,349。T 形被选中主笔的转角从 82.14° 降到 16.30°。这是已筛选接点上的方向指标，不能推算作者真实配对准确率。旧版与新版全图灰度 Dice 分别为 0.74042 和 0.74039。
5. 真实样例没有四臂换接通过阈值。合成测试包含两个相向折弯重新配成 X、T 形换接、正确十字和 T 保持不变、平行线、直角及没有墨迹的缺口。密集多笔交点和同一笔上的连续错接仍需更大范围的配对推断。

逐接点表笔号从零开始。before 和 proposed 是用原有分支估计的方向差，after 是重新编码后再测得的方向差。端点续接的 before 表示两段方向差，不能与 T 形改配的收益混算。

### 2. 柔边与径向渐变

先用浏览器导出仅供拟合的三层颜色、覆盖率和底色编号。根据线稿降低墨线附近权重。评价目标使用原图，比较普通合成与候选合成的误差。

- 局部羽化采用预乘透明度。对阴影和高光依次尝试 2.8、7.5、14 px 的高斯标准差，估计能降低误差的区域，简化为多边形，扣除顶点成本。每层取一档，也可以不使用。底色只允许处理低反差的内部接缝，限制轮廓和强色差附近的扩散。渲染时软化遮罩边界并混合锐利版和羽化版。线稿最后独立绘制。极高倍率时仅柔光缓冲的采样密度上限为每画布单位 10 像素。
- 径向渐变根据多尺度彩色残差寻找候选中心，在底色范围内比较圆形和旋转椭圆。用加权最小二乘估计色值，透过已有高光估计暗色叠加的可见度。半径归一化距离 t 限于 0 至 1，覆盖率为峰值乘 (1−t)²(1+2t)。Canvas2D 用 17 个色标近似。每张最多 60 个，平均 58.25 个，共 1,864 次额外绘制。没有增加底色边环。径向着色会吸收部分去线或颜色估计误差，不保证是真实光源。
- 工程的 feather 按 fill、shadow、highlight 保存 sigma 和 rings，坐标直接使用画布单位，空值表示关闭。radial 按 shadow、highlight 分组，每项依次是底色编号、中心 x 和 y、两条半轴、旋转弧度、RGB 色值、0–255 的峰值。先绘制该层原始 Fill，再按顺序执行径向着色。导出包含 32 份 .brush.json 和对应的 32 份 .brush。

### 同一次浏览器测量

Chrome 以 960 方框渲染，在有效画框内计算 RGB，每图等权。为测水平和垂直相邻像素，统一排除画框首行与首列作为当前像素，数值会与旧报告略有不同。突变比例在 JKL 两点都接近白色、原图各通道差值至多为 3 的相邻像素对中，统计重绘任一通道差值至少 9 的比例。该指标也会受到边缘错位影响。

|版本|PSNR ↑|MAE ↓|平滑处突变 ↓|
|---|---:|---:|---:|
|上版平滑共边|23.455 dB|8.959|0.956%|
|仅换接并重算分区|23.460 dB|8.951|0.958%|
|加局部羽化|23.607 dB|8.747|0.834%|
|再加径向着色|23.878 dB|7.977|0.825%|

新版与上版相比，32 张的 PSNR 均提高，MAE 均下降。31 张突变比例下降。4651575 从 0.288% 升至 0.357%，仅开羽化时为 0.259%，说明径向着色的硬裁剪也可能带来色界。平均未压缩工程从 265.0 KiB 增至 271.9 KiB。新版底色平均 86.56 个 Fill，最多 155 个。分区、调参和评价都使用同一批插画，结果只用于本地版本比较。

### 复现

先完成 [FAIR](#fair)，保留 snap.so、region.so、模型结果及两版缓存。使用原有 Python 依赖和带 Google Chrome 的 Playwright 环境。

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=build/fill-study/deps
python src/brush-gallery/refine.py
python src/brush-gallery/refine.py --page
build/extract/env/bin/python src/brush-gallery/capture_soft.py
python src/brush-gallery/soft_fit.py
build/extract/env/bin/python src/brush-gallery/check_refine.py
python src/brush-gallery/refine.py --zip
python -m unittest discover -s src/brush-gallery
```

[换接](../../src/brush-gallery/junctions.py) · [四层生成与打包](../../src/brush-gallery/refine.py) · [浏览器采样](../../src/brush-gallery/capture_soft.py) · [光影拟合](../../src/brush-gallery/soft_fit.py) · [渲染与编辑](../../src/brush-gallery/soft.js) · [测量](../../src/brush-gallery/check_refine.py) · [合成测试](../../src/brush-gallery/test_refine.py)
