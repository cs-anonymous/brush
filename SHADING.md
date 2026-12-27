# 先恢复底色，再把阴影和高光作为覆盖层

[Workflow-Aware 官方代码与权重核查、作者联系草稿](WORKFLOW-RELEASE.md)

[单图交互对照](build/brush-albedo/index.html) · [边缘统计](build/brush-albedo/edges.json) · [上轮 32 幅实验](LAYERED.md) · [文献条目](FILL.bib) · [相关论文条目](PROCESS.bib)

截至 2026-12-27，最值得结合的两条路线是**动漫插画的底色与明暗分离**和**指定混合模式的图层反解**。前者解决在哪里分开两个材质，后者解决一个材质内部需要几层阴影、高光，如何在换色时保留它们。

## 为什么上一版容易沿阴影切开

精简版先按成图颜色变化构造候选分界，上一轮复合填色再从 17,771 个已有面里寻找同色组。分组时限制了代表色距离。比如一件白衬衣的深紫色投影会和白色受光面相差很远，深紫色和邻近的紫色裙子反而比较接近。此时依赖成品色差容易同时切错衣袖、连错裙子。后续调节分组阈值无法可靠恢复衣袖的完整范围。

这里至少有三种边界，可能重合，也可以彼此独立。

|观察到的边|底色层如何处理|上层如何处理|
|---|---|---|
|衣袖外轮廓、领口和不同色布料拼接处|建立底色范围，优先引用已有 V4 子曲线|按底色范围裁剪光影|
|衣褶的装饰线|一片底色可以从其下方通过|保留 Stroke，按需要另加折痕阴影|
|发丝投在额头上的阴影边缘|额头底色跨过投影，不能从这里切断|投影有自己的形状，随发丝和光向调整，裁剪在受影面上|

底色应覆盖该材质可见的完整支撑范围。底色不一定是图中出现最多或最亮的颜色。若要移开实物前景、露出从未可见的背景，还需要[遮挡补全](FILL.md)。关闭投影和移开发丝是两个不同的操作。

## 直接相关的研究和实现

|优先级与资料|研究解决的问题|能借用的部分及限制|
|---|---|---|
|1 · [Ma 等，Separating Shading and Reflectance From Cartoon Illustrations，TVCG 2024](https://doi.org/10.1109/TVCG.2023.3239364) · ma2024cartoon|作者明确将人工明暗对分割、深度估计及重新打光的干扰作为动机。使用两个子网络分离卡通插画的原色与明暗。|最直接对应底色分区的前处理。论文 2023 年在线、2024 年卷期。本次核对公开摘要和[作者目录](https://moeka.me/research/)，未核实到可下载权重。没有证据表明它能独立拆出多层高光和阴影。|
|2 · [Zhang 等，Workflow-Aware Structured Layer Decomposition，2026 预印本](https://arxiv.org/html/2603.14925v2) · zhang2026workflow|在 Qwen-Image-Layered 上加入功能层标识和分层监督，输出线稿、平涂、阴影、高光。附录 A 把平涂定义成可独立换色的像素蒙版。图 5 讨论明暗交界被错误提成线条。|最接近插画师的工作流。45 组精修训练样本和 108 张生成测试图，主要针对单角色。四个功能层没有区分一影、二影等多个子层。图 9 和附录图 10 讨论混合模式，训练主要关注 Normal 阴影。[项目仓库](https://github.com/zty0304/Anime-layers)与 [Releases](https://github.com/zty0304/Anime-layers/releases) 未见推理代码和微调权重，[HF 论文页](https://huggingface.co/papers/2603.14925)未关联模型。|
|3 · [Koyama 与 Goto，Decomposing Images into Layers with Advanced Color Blending，Pacific Graphics 2018](https://koyama.xyz/project/color_unblending/download/preprint.pdf) · koyama2018unblending|给每层指定颜色分布、混合模式和顺序，反求半透明层。图 3 展示同一输入的不同可行分解，图 7 演示替换环境光，图 9 把头发、皮肤分别拆层后补笔。|最适合多层覆盖。[作者源码](https://github.com/yuki-koyama/unblending)提供 C++ 库、CLI、GUI 和 Docker 构建说明，无需神经权重。[LayerInfos](https://github.com/yuki-koyama/unblending/blob/master/LayerInfos.md) 按从底到顶配置 Normal、Multiply、Screen、Overlay 等模式。需要指定配置，不能自动认出皮肤或衣服。作者列出 LGPLv3 与商业双许可。|
|4 · [Horita 等，Fast Nonlinear Image Unblending，WACV 2022](https://doi.org/10.1109/WACV51458.2022.00325) · horita2022unblending|给定调色板与混合模式，用神经网络预测可单独编辑的透明度层，加速非线性拆层。|若优化求解过慢可参考。仍依赖给定的调色板和模式，本次未核实到可直接推理的官方权重。|
|5 · [Du 等，Image Vectorization and Editing via Linear Gradient Layer Decomposition，TOG 2023](https://doi.org/10.1145/3592128) · du2023gradient|在已分区的图像中寻找不透明与半透明线性渐变层的组合。|[有源码和十组样例](https://github.com/Zhengjun-Du/ImageVectorViaLayerDecomposition)。适合用 Fill 表达已经分离的覆盖层，输入分区质量仍是前提。|
|跟踪 · [Ou 等，Cartoon Animation Shading Removal](https://doi.org/10.1007/978-3-032-22261-9_5) · ou2026removal|同一团队延伸到卡通动画去明暗。[作者目录](https://moeka.me/research/)列 CGI 2025，Springer 论文集 2026 年出版。|本次只核实书目信息，出版社全文未能访问。不能据此断言用了何种时序约束或有预训练模型。|

### 可以立即做对照的工程

- [LayerDivider](https://github.com/mattyamonaca/layerdivider) 能按 RGB 聚类、CIEDE2000 合并、平滑后估计底色，用原图与底色的差构造效果层。可导出含滤色、正片叠底、加减等模式的 PSD。适合检验输出形式。底色仍受成品颜色聚类影响，可能重现我们遇到的边界问题。
- [Marigold IID Lighting](https://huggingface.co/prs-eth/marigold-iid-lighting-v1-1) 有公开权重。输入 sRGB，输出线性空间的反照率、漫反射光照与非漫反射残差，遵循 I = A × S + R。HyperSim 物理反照率可作为候选底色。动漫手绘的腮红、轮廓光和夸张高光未必符合物理模型，R 也不能直接当作高光层。
- [FlatMagic，CHI 2022](https://doi.org/10.1145/3491102.3502075) 与 [ShadowMagic，UIST 2024](https://doi.org/10.1145/3654777.3676332) 研究创作者如何分别规划平涂和投影，支持把错误底色边界和错误投影边界作为两种不同的编辑操作。它们从创作侧辅助上色。
- [See-through](https://github.com/shitagaki-lab/see-through) 针对可独立移动的部件分层。若问题是袖子上的暗部被当成另一块布，优先解耦底色和光影即可。

## 图 7 的单样例检查

[交互页](build/brush-albedo/index.html)可切换平涂、阴影、高光、线稿和作者的重合成图。图片来自 Zhang 等论文图 7 的 Ours 行，源图与分层图均由作者提供。页面按普通透明度从下到上叠加平涂、阴影、高光、线稿。PDF 中的有损编码、透明度和合成顺序会导致与论文重合成图有偏差。未运行作者模型，也未在图库上评测上述外部工具。

检查只使用同一组对齐的图层。关闭线稿，比较平涂 B 与合成色 B + 阴影 + 高光。用平涂透明度大于 0.95 且向内腐蚀 3 px 的区域排除剪影边界。RGB 经 5 × 5 高斯平滑，σ = 1，计算 Canny 边缘。若合成图边缘的 5 × 5 邻域内没有平涂边缘，记为未匹配。

|阈值|平涂边缘像素|加阴影|再加高光|合成边缘中未匹配比例|
|---|---:|---:|---:|---:|
|20 / 40|20,377|40,434|42,240|54.22%|
|30 / 60|15,682|32,346|32,899|55.35%|
|40 / 80|14,617|25,278|25,876|49.12%|
|60 / 120|10,266|18,330|18,249|49.79%|

多数新增边缘在叠加阴影时已经出现。这个指标反映边缘候选如何随明暗变化，包含边缘偏移、压缩伪影和检测阈值的影响。它无法估计真实逻辑分区的错误率，也不能外推为 32 幅图库的结论。

本轮修正了 [paper_input.py](src/brush-gallery/paper_input.py) 对 PDF 图 7 四通道 Pixmap 的读取，先由 MuPDF 处理黑色 Matte 并去除额外通道，再附加 PDF 中的独立软蒙版。旧缓存颜色错位，修正后六张图的 alpha 均逐像素不变，原有 alpha 线稿及固定图库结果不受影响。复现需已有 arXiv:2603.14925v2 的 PDF。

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

## 建议的 Brush 工程路线

第一阶段预测平涂候选，用 V4 作软约束。优先保留去光影后仍存在的材质边与可信轮廓。若原图有强边而底色候选上无边，把它保留给明暗层。既允许无墨材质边，也允许内部装饰性 Stroke。相同底色但需要独立编辑的两个对象仍可有不同蒙版。

第二阶段固定底色范围，在其内比较少量可解释的层栈。以一块袖子为例，先画完整底色，再试大范围柔暗、硬边折痕阴影、局部高光。每一层都可省略，可有独立的 Stroke 或 Fill，也可共享同一裁剪蒙版。跨衣袖和皮肤的同一投影可共用轮廓，按受影材质分别定色。正片叠底适合保留底纹，滤色适合提亮。还要保留 Normal 覆盖以处理手绘色偏和不透明色块。按实际混合模式反求每层参数，避免把已有 Normal 图层直接换成 Multiply 后重复压暗。

第三阶段把拟合出的连续透明度场转换为少量硬边 Fill、渐变 Fill 或柔边 Stroke。用可见重建误差、层数、独立路径长度与控制点数共同控制复杂度。多个 Multiply 层可等效合成一张乘数图，单张 RGB 一般不能唯一决定一影和二影。只有在轮廓、柔度、编辑用途确实不同的地方，才有理由保存成不同层。

最有辨别力的验收是换色与关灯。对同一批 32 幅固定 V4，比较当前精简版、LayerDivider、反照率引导、少量人工指定底色加 unblending 的方案。先用原画师分层样本或已知底色的合成例标记材质边、纯明暗边、跨阴影同材质点对及不同材质同色点对。记录材质边召回、纯明暗边误切率、点对同组准确率、换色漏改和越界面积。关掉阴影后底色应完整，换衣服颜色后阴影形状应稳定，开回所有层再衡量重建质量。这些是待做的实验。
