# 高保真笔画矢量化 · 已有方法能直接用到哪一步

2026-12-28 · [同步放大三个局部](build/prior/index.html) · [交叉线](build/prior/route.jpg) · [拟合前后](build/prior/geometry.jpg) · [分块密度](build/prior/patch.jpg) · [29 份结果](metrics/prior.csv)

研究目标见[多尺度实验](SCALES.md)。这轮固定输入，保留现成方法的原生输出。先检查一段眉弓、睫毛或头发能否作为独立路径被选取，再查位置、粗细和灰度。只恢复一张看起来相近的矢量图，仍可能把一根头发拆成多块。

**结论**　已跑通的方法中，VMV 加项目线宽估计最适合继续作为参照。PolyVector 可以提供另一个交叉解释，DeepSketch 可以检查欠采样区。两种中心线都需要另行恢复笔宽。MARVEL 适合看分块重绘的外观代价。未发现能直接替换整条流程、同时解决眼睑误接、完整笔画和外观恢复的现成结果。

## 1. 交叉处的线究竟怎么走

|工作与可用材料|实际解决的问题|对密集插画的判断|
|---|---|---|
|[Polyvector Fields，2019](https://doi.org/10.1145/3202661) · [MIT 代码](https://github.com/bmpix/PolyVectorization)|在可能交叉的位置容纳多个局部方向，沿场追踪并整理为曲线网。|已运行。眼睑形状更简单，部分发丝和眉弓也跟着消失。512 与 1024 都有漏线。|
|[Keypoint-Driven PolyVector Flow，2021](https://puhachov.xyz/publications/keypoint-driven-polyvector-flow/) · [作者仓库](https://github.com/ivanpuhachov/line-drawing-vectorization-polyvector-flow)|端点、尖角和交叉等关键点引导曲线走向与连接。|下载的仓库有预测权重 prediction/best_model_checkpoint.pth。矢量化 CMake 要求 Qt5 和 Gurobi，本机未配置所需 Gurobi，未实测。不能把上一行的结果归给这一篇。|
|[Zhang 等，2022](https://doi.org/10.1111/cgf.14485)|检查墨迹两侧边界的延续性，保留可靠骨架点，再重建不可靠部分。|特别适合检验粗睫毛和细发丝相交。灰度粘连区的边界可靠性尚待验证。未定位到可核实的作者实现。|
|[Bao 等，2023](https://doi.org/10.1111/cgf.14787)|对已有曲线网全局贴合中心线，再细化交叉点局部几何和连通性。|更适合检查已有路径的弯折。未找到直接可用的官方代码，也未确认能补回缺失的整段睫毛。|
|[DeepSketch，2024](https://cragl.cs.gmu.edu/sketchvector/) · [MIT 代码](https://github.com/Nauhcnay/Deep-Sketch-Vectorization) · [权重](https://huggingface.co/waterheater/deepsketch)|由距离场和神经双轮廓提取恢复几何，预测关键点与欠采样区，局部修正连接，支持交互修正。|已运行。拟合前的几何有参考价值。默认线宽无法还原 JKL 的深浅。作者批处理脚本中的可选 Bézier 分支出现异常跨图斜线。|
|[VMV，2026](https://igl.ethz.ch/projects/involution-stroke-vectorization/) · [MIT 代码](https://github.com/verven/InvolutionStrokeVectorization)|预测中心线后为交叉处的入射分支配对。|复用同一输入的既有结果。分支已丢失时，配对无法凭空恢复。当前实测包含项目自己的笔宽估计、压缩与渲染。|
|[StripMaker，2023](https://github.com/squidrice21/StripMaker)|对已有矢量草图中感知上属于一笔的重复笔迹归组。|可研究眉弓双描，输入要先有笔画，存在合并相邻独立发丝的风险。作者要求有许可的 Gurobi，未实测。|

**如何读图**　查看器点「交叉线」，先看画面左侧眉毛通过刘海的地方，再看右眼外眼角。PolyVector 图面较疏，不能用结点少证明配对更好。DeepSketch 的 RDP 版仍有断笔。VMV 细节更齐，但有粘连和小圈。这里没有逐笔标注，无法报告交叉配对正确率。

## 2. Bézier 是如何得到的

- [General Virtual Sketching，2021](https://github.com/MarkMoHR/virtual_sketching)通过动态窗口和连续虚拟笔动作，逐段预测二次 Bézier 和变宽信息。它直接生成中心线与笔宽，是剩余公开工作里最值得优先独立复测的一篇。仓库链接了预训练模型，要求 TensorFlow 1.12–1.15，本轮未搭建旧环境，未验证权重下载。
- DeepSketch 作者的 predict_s1.py 先导出 refine.svg，再做笔画遍历、分组以及可选简化。README 推荐的 --refine --rdp 生成折线。--refine --bezier 调用 fitCurve，生成三次曲线。两者都输出固定 SVG 线宽。截图样例在 1024 输入的拟合前 SVG 没有长斜线，最终 Bézier 版出现穿过面部的长斜线。中间还包含分组，不能直接断定是哪一行代码导致。拟合前的一个 path 包含大量不连续子路径，不能按一个笔画解读。
- [MARVEL，2023](https://doi.org/10.1109/TCSVT.2023.3309786) · [MIT 代码和权重入口](https://github.com/SwordHolderSH/Mang2Vec)。策略模型在分块画布上生成绘制动作，保留本地动作缓存。面向用户导出的 SVG 是有灰度的闭合笔迹形状，含三次曲线和局部裁剪。分块越细越能重建睫毛外观，也越难跨块独立编辑一根长发。作者脚本用 128 像素块和 127 像素原点步距，导出存在位置偏差，未对分数做配准修正。

## 3. 笔刷外观最接近目标的论文

[Chen 等，SIGGRAPH 2026](https://igl.ethz.ch/projects/2DGS-vectorization/) · [论文 PDF](https://igl.ethz.ch/projects/2DGS-vectorization/Paper.pdf) · [Disney 项目](https://studios.disneyresearch.com/2026/07/16/2d-gaussian-splatting-for-bezier-spline-line-art-vectorization/) · [作者主页](https://www.chentianhao.me/) · [作者仓库](https://github.com/chenth44?tab=repositories)

阅读原文第 3、5 节后，最重要的发现是这项工作同时处理初始化、几何、外观和漏笔。

1. **连接**。二值骨架形成八邻域图，结合深度和 DINOv2 特征判断相邻点同属一笔的可能性。交叉处移除低亲和边，三岔口还偏好直行。子图欧拉化后遍历，拟合三次 B 样条再转成 Bézier。近邻的同色发丝是否能靠语义、深度区分，论文没有给出本任务的专项指标。
2. **笔画**。三次 Bézier 链描述中心线，独立函数描述沿归一化弧长变化的宽度。沿法线建立局部坐标，笔刷纹理可以重复和平移，再由高斯采样与可微渲染拟合外观。这与现有 B6A 的几何和压感分离相容。原生纹理、透明度分布以及曲线类型不能无损写进当前 B6A。
3. **平滑与补笔**。优化约束相邻曲段连接和过大曲率，剔除低透明度笔画，按 Chamfer 距离简化控制点。用距离变换检测未覆盖的前景并添加新 Bézier。上一轮眼睑缺口有对应机制，但补出的几段能否成为完整一笔仍要检查。
4. **两套配置**。第 5.1 节纯线稿采用每笔恒宽、1×1 纹理、200 次迭代且仅用重建损失。纹理线稿使用八次宽度多项式、16×32 纹理、1000 次迭代和几何约束。不能把纯线稿表格解读成已验证变宽恢复。论文在 369 张基准的干净线稿上报告相对 DeepSketch 的 Chamfer 距离和笔长差分别降低 35.17% 和 55.41%。其表中没有 VMV，也没有这三张 JKL 输入。

截至本轮，以上项目页、第一作者公开仓库及按题名检索的 GitHub 结果未发现完整实现。公开可读的论文与补充材料不足以直接调用。论文提到复杂纹理、噪声仍可能产生多余笔迹。

容易混淆的是 [Liu 等，NeurIPS 2025，Bézier Splatting](https://github.com/xiliu8006/Bezier_splatting)。有官方代码，可优化开放与闭合曲线并转 SVG，依赖指定 gsplat。可用于评估曲线渲染与增删，但没有复现 Chen 的拓扑分组和笔刷纹理流程。本轮没有运行。

## 4. 在相同输入上实测

沿用上轮 8755417、8659492、9246148 的 JKL 1024 局部缓存。三张均为 1024 方形，逐字节核对。对照范围是三个脸部局部，不是 32 张整图。所有方法都没有人工移动控制点。

|方法|三图平均墨量重合度|目标墨迹在输出 2 px 内|输出墨迹在目标 2 px 内|
|---|---:|---:|---:|
|VMV + B6A|0.794|99.3%|96.8%|
|PolyVector 512|0.568|77.9%|约 100%|
|PolyVector 1024|0.357|76.6%|约 100%|
|DeepSketch 512 RDP|0.376|82.9%|94.3%|
|DeepSketch 1024 分组拟合前|0.368|84.3%|96.3%|
|DeepSketch 1024 Bézier|0.287|83.9%|77.7%|
|MARVEL 8×8|0.371|61.1%|71.2%|

浏览器在同一白底 1024 画布重绘，取灰度墨量交集的两倍除以两幅总墨量。后两列把灰度小于 223 的像素视作墨迹，以双向距离容差分别检查漏画和多画，仍受线宽影响。PolyVector 512 的 1 px 线在 1024 画布上约占 2 px。DeepSketch 1024 输出 2048 画布的 1 px 线，归一后约占 0.5 px。这些值反映直接使用导出物的效果，不能当作中心线算法排名。上轮使用 960 评价画布，分数不直接横比。

只在 8755417 增测 MARVEL 16×16 与官方示例 32×32。8、16、32 每边分块的 SVG 分别含 2560、9160、29720 个 path，大小约 0.74、2.74、9.07 MiB。32 档缩小时外观最接近目标，仍能看到分块和灰色块。path 数不等于逻辑笔数。VMV 加 B6A 该局部为 560 笔、19132 字节，文件大小还受到 SVG 文本精度和编码差异影响。

## 5. 工程记录

- DeepSketch 使用作者 full 权重。512 用 GPU，1024 在可用显存下溢出，改用 CPU。命令为 python predict_s1.py --input INPUT --output OUTPUT --refine --bezier --device cpu，512 改为 --device cuda --resize_to 512，另将 --bezier 替换为 --rdp 做推荐配置。跳过写完 SVG 之后依赖外部程序的 PNG 预览。
- PolyVector 按作者 CMake 列表编译无 GUI 的 CLI，OpenCV 4.6、Eigen 3.4、Boost 1.83。输入改为等价的 BGR 原始字节以省去图像编解码依赖。512 输入由区域平均降采样得到。展示时移除作者调试背景图并改为黑线。
- MARVEL 使用作者 actor.pkl，python main.py --img=INPUT --actor=./model/actor.pkl --max_step=40 --divide=8。兼容新版 NumPy 的类型别名和不规则数组。查看器只规范 SVG 的 clipPath 大小写。基线取自上一轮 B6A 初稿。
- [对照与测量脚本](src/extract/prior.py)和[查看器模板](src/extract/prior.html)依赖本地 build/prior 和 build/scales 缓存。运行 build/extract/env/bin/python src/extract/prior.py 重新生成页面和 CSV。未上传论文代码、模型和图库。文献依据包括作者实现、项目说明、OpenAlex 和上轮检索。Zhang、Bao 两篇采用摘要层面判断，未宣称复现。
