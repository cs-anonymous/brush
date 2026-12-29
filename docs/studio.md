# Brush Studio 工作流与评测

[文档目录](README.md) · [快速安装](../README.md#start) · [工程格式](format/studio.md) · [遮挡结构草案](design/occlusion.md)

**当前版本** · 输入一张静态插画，输出可独立重绘的 `brush-studio/1` 工程。底色、阴影、高光、线稿共享一张平面图。当前可以开关绘制层、调整填色和回放，无法从一张合成图中直接取出被头发遮住的完整脸部。

[使用](#use) · [算法](#pipeline) · [自建图库](#gallery) · [服务接口](#api) · [评测结果](#results) · [验证](#verify) · [数据与依赖](#rights)

<a id="use"></a>

## 1. 从上传到导出

按[首页步骤](../README.md#start)安装并启动服务。初次试用建议选择有清晰轮廓和大块色面的插画。

1. **上传。** 选择「快速提线 · CPU」和「均衡」。PNG、JPEG、WebP 需为静态图，最多 16 MiB、2,400 万像素，单边 8 至 16,384 像素，长宽比上限 64∶1。透明区域会合成到白底。
2. **看线。** 切换原图与线稿，放大眼睛或发丝，打开各笔分色。留意原本连续的线有没有被切碎，相邻笔画有没有误合并。
3. **看面。** 围面页中，青色边界复用已有笔画，橙色边界来自透明辅助笔。没有出墨的辅助笔也参与闭合区域。
4. **改色。** 依次检查底色、阴影、高光、合成。点选底色或单独显示某层后点选 Fill，修改色标。若几个不相连的区域共用同一个 Fill，它们会一起改变。重置可回到初始填色。
5. **回放。** 按笔画长度和填色指令安排播放，支持跳转和变速。顺序是推算结果，不能据此判断原作者的创作过程。
6. **保存。** 上传结果不会自动存进作品馆。离开页面前下载需要的文件。网页目前没有导入已下载工程的入口。

| 文件 | 内容与用途 |
|---|---|
| `.brush.json` | 完整工程，含路径、外观、笔色、边表、闭环、渐变和羽化。优先留存这一份。 |
| `.brush` 与 `.paint` | B6A 文本线稿与配套 BGa2 外观。两者不含彩墨色标和 Fill。 |
| `.svg` | 矢量轮廓与渐变。软笔用五层矢量带近似，文件可能较大，边缘与网页渲染可能有差异。 |
| `.png` | 按有效画框的两倍尺寸输出栅格图。 |

<a id="pipeline"></a>

## 2. 当前端到端算法

```mermaid
flowchart LR
    A[对齐原图] --> B[CPU 或 Restore]
    B --> C[B6A 和 BGa2]
    C --> D[可见笔段与约束三角网]
    A --> E[估计墨线下的颜色]
    C --> E
    E --> F[分区和边界贴合]
    D --> F
    F --> G[共享边和闭环]
    F --> H[底色与光影拟合]
    H --> I[彩墨与工程校验]
    G --> I
    I --> J[浏览器重绘与导出]
```

| 环节 | 当前做法 | 入口 |
|---|---|---|
| 画布对齐 | 处理 EXIF 方向，等比缩放到长边 960，居中填白并保留有效画框 | [pipeline.py](../src/studio/pipeline.py) |
| 提线 | CPU 取局部暗谷、骨架和宽度。可选 Restore 从 JKL 灰度图与 VMV 中心线恢复路径 | [inputs.py](../src/studio/inputs.py) · [restore.py](../src/studio/restore.py) |
| 外观与去墨 | 校验路径和外观往返，按可见笔段计算覆盖率，只对有笔触支撑的窄暗线估计底色 | [ink.py](../src/studio/ink.py) · [coating.cpp](../src/studio/coating.cpp) |
| 分区 | 对可见笔段求交、约束三角剖分、区域合并、图割贴边，优先沿已有墨线落边 | [planar.py](../src/brush-gallery/planar.py) · [topology.py](../src/studio/topology.py) |
| 填色 | 比较纯色、线性与椭圆径向渐变，合并相近色，分解可解释成邻域底色叠加的光影 | [paint.py](../src/studio/paint.py) |
| 柔光 | 合并平缓色带，拟合局部径向光斑，在选定的区域组合内羽化 | [shading.py](../src/studio/shading.py) |
| 工程 | 按样式拆出连通区域，建立共边表、闭环和辅助笔，再拟合彩墨，验证边的方向与归属 | [pipeline.py](../src/studio/pipeline.py) |
| 展示 | 解码笔画，抵消同 Fill 内部的正反边，按绘制层合成，生成回放和下载文件 | [engine.js](../web/engine.js) · [export.js](../web/export.js) |

**提线方式与填色档位相互独立。** CPU 版不需要权重，适合本地试用。Restore 复用[冻结的结构清理流程](history/restore.md#restore)，需要本地的 JKL、VMV、PyTorch、原生拟合库及 StripMaker 适配环境。文件检测无法代替依赖检查。若选项出现但运行环境不完整，可用 `BRUSH_MODELS=0 python app.py` 只启用快速提线。

| 档位 | 用途 | 分区代价 | 渐变代价 | 色板代价 | 贴边参数 | 简化容差 |
|---|---|---:|---:|---:|---:|---:|
| compact 精简 | 方便大块改色 | 90000 | 138000 | 136000 | 1.60 | 0.64 |
| balanced 均衡 | 默认，当前 32 图评测 | 46000 | 85000 | 78000 | 0.90 | 0.47 |
| fine 精细 | 保留更多小范围纹理 | 18000 | 38000 | 28000 | 0.58 | 0.39 |

这些参数属于生成策略。精简、精细的最终参数尚未按同一流程复测全部 32 图。复杂背景、照片、细小纹理和贴近画框的路径仍可能造成色带、碎面或围面失败。

<a id="gallery"></a>

## 3. 生成自己的作品馆

将图片放到同一个目录，以下命令用快速提线批量处理。将 `/path/to/images` 换成实际路径。选用独立输出目录，避免覆盖已有图库。

```bash
python -m src.studio.gallery --input /path/to/images --out build/my-gallery --preset balanced --jobs 2
BRUSH_GALLERY=build/my-gallery python app.py
```

生成器按文件名排序，写入 `manifest.json`，每件作品都有 `reference.png`、`thumb.webp` 和 `project.json`。更换图库后重启服务。默认查找 `build/studio/gallery`，若无清单则尝试 `demo`，两处均无数据时从上传开始。

**复查原有研究集。** 仅在本地已有 `build/brush-gallery/manifest.json`、32 张原图、`build/brush-light/<id>/final.brush`、`line.png` 及完整 Restore 环境时使用下列命令。已有线稿按指纹校验后跳过。普通安装无需执行此步骤。

```bash
export PYTHONPATH=src
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python -m src.studio.restore --jobs 2
python -m src.studio.gallery --benchmark --out build/review-gallery --jobs 2
BRUSH_GALLERY=build/review-gallery python app.py
```

<a id="api"></a>

## 4. 本地服务与接口

[app.py](../app.py) 默认监听 `127.0.0.1:7860`。环境变量 `BRUSH_HOST`、`PORT` 控制监听地址，`BRUSH_JOBS` 控制转换并发数，默认 2，Restore 同时最多 1 个。原生编译器由 `CXX` 指定。临时排查可打开 `BRUSH_DEBUG=1` 查看工作进程错误输出。

| 请求 | 行为 |
|---|---|
| `GET /api/gallery` | 返回作品清单、模型选项与上传字节上限 |
| `GET /api/gallery/{id}/project.json` | 取得指定作品的工程，同目录还可读取参考图和缩略图 |
| `POST /api/convert?preset=balanced&mode=cpu` | 请求体为原始图片字节，按行返回 NDJSON。可选模式为 `cpu` 或已启用的 `restore` |

```bash
curl -N -H 'Content-Type: image/png' --data-binary @drawing.png \
  'http://127.0.0.1:7860/api/convert?preset=balanced&mode=cpu' > build/result.ndjson
```

进度行包含 `step`，成功行包含 `project` 和 `stats`。检查末行是否含 `error`，流式响应开始后的错误也可能返回 HTTP 200。CPU 和 Restore 工作进程的超时分别为 150 和 900 秒。服务端不把上传写入图库，图片会发往当前运行服务的机器。默认安装面向本机，未包含面向公网的账户和访问控制。

<a id="results"></a>

## 5. 结果与统计口径

### 32 张全图 · 当前均衡版本

[逐图 CSV](../metrics/brush-studio.csv) 来自冻结的 6,614 笔线稿，采用统一的全图 Restore 设置，没有手工眼窗。对每件工程用 Chrome 在 960 画布重绘，在有效画框内与对齐原图比较，最后按图等权平均。转换返回的 `stats` 使用内部预测，不能直接代替浏览器重绘结果。

| 指标 | 每图均值 | 最小至最大 |
|---|---:|---:|
| PSNR，dB | 27.55 | 23.61 – 32.07 |
| RGB MAE，0–255 | 5.37 | 2.12 – 7.33 |
| 笔画 | 206.69 | 79 – 390 |
| 内部辅助笔 | 1,310.53 | 561 – 2,411 |
| 闭合区域 | 792.94 | 337 – 1,355 |
| Fill | 223.06 | 66 – 466 |
| 引用多个区域的 Fill | 74.41 | 29 – 145 |
| 内边长度中复用原笔的比例 | 28.67% | 16.63% – 43.47% |

- `psnr` 按 RGB 均方误差计算，峰值 255。`mae` 为逐通道平均绝对误差。`large` 是至少一个通道绝对误差超过 50 的像素比例。
- `triangles`、`regions`、`cells` 分别记录三角形、拟合分区与按样式分开的连通区域。`aux` 排除画框，`guide_points` 为内部辅助笔点数。`reuse` 按每幅图的 `ink_length / (ink_length + aux_length)` 计算。
- `base / shadow / highlight` 按职责分类，`solid / linear / radial` 按着色方式分类。两组各自合计 7,138 个 Fill。`compound` 记录复合 Fill，`feather` 记录局部羽化项。

从早期均衡实验到当前参数，平均 Fill 约从 283 降至 223，辅助笔约从 1,599 降至 1,311，同时平均 PSNR 从 27.76 降至 27.55 dB。保留了这次简化取舍。部分区域仍有短辅助笔和色带，图像误差无法证明推断的层次与原画工程一致。

### 线稿的两组独立实验

- [B6A 八份样本](format/b6a.md#定稿实验)用于格式、编码成本、重绘和线宽比较。它们合计 7,100 笔。
- [三张 1024 局部裁切图](history/restore.md#restore)用于结构接笔和简化。取 [CSV](../metrics/brush-restore.csv) 中 `mode=restore` 的三行，平均灰度 Dice 为 90.27%，共有 663 笔、3,099 个几何插值点、2,436 个内部样条区间。按实验中的急转定义计数为 0。图像有调参和手工眼窗，不能外推到全图或新上传图片。

<a id="verify"></a>

## 6. 验证

只安装 Python 即可运行八份 B6A 的指纹与编解码检验。第二条命令按原始坐标提取示例眼睛的 9 笔。

```bash
python verify.py
mkdir -p build
python examples/select.py eye > build/eye.brush
```

`python verify.py --full` 还要有早期 B6 样本、定稿渲染和目标线稿等本地中间文件，详见[原始实验](format/b6a.md#最短复现路径)。旧版填色与提线测试另有依赖，参见[填色测试](history/product.md#填色测试)及[Restore 复现](history/restore.md#复现多笔实验)。

<a id="rights"></a>

## 7. 数据与依赖

- GitHub 保存源码、研究文档、实验表格及原有的八份 B6A 格式样本。32 张第三方原画及其生成工程、生成报告、下载包、模型权重和本机库未随仓库发布。样本来源见[原始记录](format/b6a.md#输入和样本来源)及[批处理记录](format/b6a.md#多游戏插画批量转写)。
- 早期素材说明在 [Wacom 样本](../src/brush/samples/README.md)和[矢量原图](../src/brush/samples/art/README.md)。素材与软件各按其授权使用。自建图库会暴露清单中列出的参考图和工程，分享前需确认图片和改编内容的使用范围。
- CPU 依赖见 [requirements.txt](../requirements.txt)。[Triangle 的 Python 封装](https://github.com/drufat/triangle)与[底层 Triangle](https://www.cs.cmu.edu/~quake/triangle.html)分别有授权条件。商业使用或分发前需核查底层库的许可。可选提线模型、StripMaker 与 StrokeStrip 的使用范围也应逐项核对。
- 仓库当前没有为整个项目指定统一开源许可。新设计只引用 EasyVtuberLive2D 的公开资料，没有打包其代码、图层或权重。
