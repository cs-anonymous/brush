# 从现有矢量化结果补回缺失笔画

[交互对照](build/fusion/index.html) · [上眼睑缺口](build/fusion/gap.jpg) · [逐笔来源](build/fusion/repair.jpg) · [原生渲染](build/fusion/native.jpg) · [全部测量](metrics/ensemble.csv)

**最值得复用的是跨尺度补线。** 在已知的上眼睑缺口，同一模型换一个输入尺度，就能取得大部分收益。多模型集成进一步补足局部墨迹，但放大后仍能看见睫毛堆黑、交叉处折返和断开的眉毛。保留现有四层工程及 B6A 规范，实验独立放在 `build/fusion`。

## Chen 等人的 2026 实现在哪里

截至 2026-12-28，未找到 [2D Gaussian Splatting for Bézier Spline Line Art Vectorization](https://igl.ethz.ch/projects/2DGS-vectorization/) 可直接运行的完整实现。检索覆盖题名的有重音和无重音拼法、项目简称、GitHub 仓库与 README、第一作者的公开仓库及分支。

- [ETH 项目页](https://igl.ethz.ch/projects/2DGS-vectorization/)、[补充材料](https://igl.ethz.ch/projects/2DGS-vectorization/Supplemental-Material.pdf)、[Disney](https://studios.disneyresearch.com/2026/07/16/2d-gaussian-splatting-for-bezier-spline-line-art-vectorization/) 和[作者主页](https://www.chentianhao.me/)可获得方法与参数。未见从线稿分图到变宽、纹理和优化的完整代码。
- 第一作者的 [gsplat](https://github.com/chenth44/gsplat) 有 main 和 billboards 两个公开分支，目录未发现整套笔画恢复管线。[同名第三方仓库](https://github.com/Zantall/2D-Gaussian-Splatting-for-B-zier-Spline-Line-Art-Vectorization/tree/f351d9df4c8311413366d103f083720c5cecc3f2) 下载后只有两份 PDF。[另一个命中](https://github.com/DungK5UIT/Centerline-extraction)在引用处明确说明没有采用可微优化。
- ACM 详情页返回 403，学术索引 API 有限流。上述结论仅限已核实的公开渠道。下文的 Liu 模型是另一篇论文，数据不能归到 Chen 方法名下。

## 运行了什么

沿用[上一轮](PRIOR.md)的 8755417、8659492、9246148 三张脸部裁剪。固定普通版 JKL 输入，均为 1024 × 1024。两种新增方法各跑一次，保留官方渲染、可再编辑的参数和几何诊断 SVG。

|方法|实测配置|输出及解释|
|---|---|---|
|[General Virtual Sketching，SIGGRAPH 2021](https://github.com/MarkMoHR/virtual_sketching/tree/41d0fd9db2eb9603ecc314bc1ece72d554271bda)|官方 clean line 权重 p2s-75000，TF 1.15 CPU，单次采样，Python 与 NumPy 种子 42|NPZ 存光标、笔状态、二次曲线及半径变化。按连续落笔分组，越界截断时另起。原生渲染保留压感，诊断 SVG 仅呈现中心线。|
|[Bézier Splatting，NeurIPS 2025](https://github.com/xiliu8006/Bezier_splatting/tree/9612a228bc0662e26e06840f2ed2b187bc366f8c)|官方开放曲线模式，初始 512 条，每条 3 段三次曲线，学习率 0.005，15,000 步，种子 42，RTX 3090|优化后分别为 486、492、497 条，用时 158、165、176 秒。保留 checkpoint，直接读取 10 个控制点。仓库的 SVG 示例面向闭合填充，另导出开放路径检查。|

Liu 原生渲染最贴近灰度目标。它允许白色覆盖、深度、逐段不透明度、横向高斯尺度与重叠。8755417 中，486 条曲线有 273 条的 RGB 截断后均值超过 0.95。把所有路径改成黑色会把白笔也画出来。查看器的「墨量」按每段 sigmoid 不透明度乘以一减平均颜色来显示等宽线。1,458 段中 925 段的这个值低于 0.05。此示意忽略叠加与遮挡，不能据此删除白笔。即使按墨量显示，仍可见数段在眼角绕回，不能把整条曲线直接当成一笔睫毛。

## 同尺度路径集成

复用 VMV 的 B6A 作为初始集合，候选几何取自 PolyVector 两档、DeepSketch 512 RDP 和 1024 拟合前、GVS 及 Liu。DeepSketch 1024 仅串联度为 2 的相同端点，到交叉处停下。跳过此前产生长斜线的 Bézier 导出。MARVEL 只有填充轮廓，未参与。各路径重新按目标估宽，来源只说明几何来自哪里，不继承模型的颜色或压力。

1. 映射到 960 单位的 B6A 画布。每段 Bézier 取 48 个间隔，按 0.65 单位简化。过滤长度不足 12、急折返、过密和偏离目标墨迹的候选。原 VMV 短笔不受此门槛影响。
2. 沿法线每 0.5 单位采样到两侧各 4 单位，在浅色空隙停止。中值与高斯平滑后复用保峰谷宽度编码，同时尝试估计宽度的 100% 和 65%。
3. 用已有 `optimize.Local` 计算局部抗锯齿覆盖，按透射率相乘。用灰度绝对误差的减少量减去每笔 1.8、每个宽度节点 0.09 和新增墨量的 9%。按初始收益排序，逐笔重新计算，正收益才加入。同一候选只取一个宽度。最后逆序尝试移除笔画，局部误差不增加才移除。筛选用近似光栅器，最终测量用 Chrome 中实际的 B6A 渲染器。
4. 整条版保留原路径单元。分段版额外允许 GVS 和 Liu 的原生 Bézier 段独立入选。没有逐像素拼图，也没有人工指定眼睛位置来指导选笔。整条和子段可能同时入选，尚未做父子互斥与交叉重连。

灰度重合度定义为两张图逐像素较小墨量之和的两倍除以总墨量。表中取三张等权平均，笔数和字节为三张合计。原生渲染包含各自的笔刷外观，只有下方五行使用同一 B6A 渲染器。

|输出|重合度|墨量召回|墨量精度|路径数|B6A 字节|
|---|---:|---:|---:|---:|---:|
|GVS 原生|0.7436|0.7544|0.7346|995|—|
|Liu 原生|0.9107|0.8919|0.9304|1,475|—|
|VMV 基线|0.7936|0.8003|0.7871|1,274|45,657|
|仅删冗余|0.7937|0.7970|0.7907|1,015|40,570|
|加 DeepSketch 和 PolyVector|0.7975|0.8054|0.7898|1,125|43,344|
|再加 GVS 和 Liu 整条|0.7977|0.8060|0.7897|1,131|43,544|
|允许原生分段|0.7991|0.8089|0.7895|1,173|44,387|

三张整条集成均没有采用 Liu 整条路径。允许分段时分别采用 17、9、4 段 Liu 几何。8755417 左眼从 0.7956 升至 0.8151，右眼从 0.7846 升至 0.7927，眉毛从 0.7334 升至 0.7391，发丝从 0.5453 降至 0.5428。8659492 的分段版从 267 笔增至 269 笔。节省笔数主要来自删除冗余，无法推断逻辑笔画数量更准确。

## 2048 提线的缺口能补回来吗

[多尺度实验](SCALES.md)中眼睑缺失的具体案例来自 2048 版 JKL。本组固定它为新目标，裁剪仍为 1024 × 1024。基线用这张线稿原有的 VMV，候选都来自已配准的普通版 1024 提线，按新目标重新估宽、筛选。没有在 2048 重新训练或跑一遍 Liu。两组的目标线稿不同，不能跨表比较绝对分数。

|候选|三图平均重合度|8755417 上眼睑重合度|上眼睑墨量召回|上眼睑墨量精度|
|---|---:|---:|---:|---:|
|原始 VMV|0.7847|0.5738|0.4533|0.7814|
|仅删冗余|0.7850|0.5730|0.4510|0.7854|
|仅补 VMV 1024|0.7914|0.7796|0.7979|0.7622|
|仅补其他四种方法，允许分段|0.7949|0.7918|0.8196|0.7657|
|全部候选|0.7951|0.7978|0.8378|0.7615|

上眼睑取画面左眼的矩形 x ∈ [370,552)，y ∈ [482,549)，包含穿过眼睛的发丝。它是已知失败位置的诊断窗口。没有人工路径真值，这些分数无法判断笔画的语义连接。打开「2048 缺口」再看「补线来源」，能看到上眼睑中段回来了，但眼角几笔叠得太黑，精度也下降了。三张脸部小样不能代表全部 32 张图。

**工程选择**。优先用另一尺度的同模型候选修补缺口。若已有 DeepSketch 和 PolyVector 输出，可加入候选。对普通版，在这两者之上加入 GVS 和 Liu 分段只多约 0.0015 重合度，暂不建议为每张图默认运行 15,000 步优化。Liu 更值得研究的部分是如何在可编辑的中心线上保留柔边和浓淡。建议后续固定路径，对比仅优化外观与修正交叉连接各自的收益。

## 操作与复测

在[查看器](build/fusion/index.html)中滚轮缩放、拖动平移。点击任意 Brush 笔画会高亮整笔，显示来源、锚点数和 B6A 原文，可临时隐藏，下载仍含原始完整笔画。来源编号从零开始，`LiuSeg #12.1` 指第 13 条路径的第 2 段。彩色原图、JKL 与官方渲染为像素参考，SVG 只检查几何。各 `.brush` 在浏览器中实时渲染。

- [参数读取及曲线导出](src/extract/paths.py) · [集成](src/extract/ensemble.py) · [交互页面](src/extract/ensemble.html) · [测量与浏览器检查](src/extract/ensemble_report.py)
- 先准备 [PRIOR](PRIOR.md) 和 [SCALES](SCALES.md) 的本地输出及 `build/extract/<id>/original.png`。外部仓库、运行时、权重和作品放在忽略的 `build/fusion` 下。完整实验不随 Git 分发。
- GVS 源码目录 `virtual_sketching-main`，Python 3.7、TensorFlow 1.15.0、NumPy 1.18.5、protobuf 3.20.3。[官方模型目录](https://drive.google.com/drive/folders/1Uoq9NWVNtNmrJzGT9PVSVrv8MZ7zfya0)选择 `pretrain_clean_line_drawings.zip`，解压到 `outputs/snapshot/pretrain_clean_line_drawings/`。将对应 JKL 复制到 `sample_inputs/clean_line_drawings/`。运行 `python test_vectorization.py --input 8755417.png` 等。此次关闭彩色顺序图，将 TF 线程设为 6/1，解析命令行后设定 NumPy 与 random 种子。官方采样有随机性。
- Liu 源码目录 `Bezier_splatting-main`，PyTorch 2.12、CUDA 13.0、[指定 gsplat 提交](https://github.com/XingtongGe/gsplat/tree/bcca3ecae966a052e3bf8dd1ff9910cf7b8f851d)。将该包目录的上级加入 PYTHONPATH，用 Ninja 即时编译。把 JKL 灰度复制成等值 RGB 放入 `build/fusion/DIV2K`。在训练脚本将浮点种子传给 NumPy 前转为 int，并关闭 autograd 异常追踪。以一张图为例，在 Liu 源码目录执行以下命令。

```bash
python train_withsvg.py --data_name DIV2K --image_name 8755417.png -d ../ \
  --model_name GaussianImage_Cholesky_svg --num_curves 512 --mode unclosed \
  --lr 0.005 --bezier_degree 3 --iterations 15000 --seed 42
```

三张的模型结果就绪后，从 Brush 仓库根目录运行。第一个脚本使用项目原压感编码依赖和 PyTorch，第二个使用带 Playwright 的环境和 Chrome。

```bash
python src/extract/ensemble.py
build/extract/env/bin/python src/extract/ensemble_report.py
```

每个样例保留逐笔映射 JSON 与同名 Brush。报告检查切换视图、选择、隐藏、恢复与所有样例的实时渲染。详见 [CSV](metrics/ensemble.csv)，`hi` 开头各行按 2048 版 JKL 评分，`paths_full` 和 `brush_bytes` 始终指完整裁剪。
