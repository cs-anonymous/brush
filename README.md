# Brush Studio

**从一张插画恢复可编辑的矢量笔画与多层填色，逐步查看它是怎样画出来的。**

[快速开始](#start) · [全部文档](docs/README.md) · [当前算法](docs/studio.md) · [工程格式](docs/format/studio.md) · [遮挡结构设计草案](docs/design/occlusion.md)

在浏览器中上传一张插画，沿着 **原图 → 线稿 → 围面 → 底色 → 阴影 → 高光 → 合成** 检查还原过程。放大眼睛查看每一笔，点选色块修改渐变，或拖动时间轴回看 Stroke 和 Fill 的绘制顺序。

| 状态 | 内容 |
|---|---|
| **已定稿** | [B6A](docs/format/b6a.md#文件规范) 保存单笔路径与可变线宽。[Restore](docs/history/restore.md#restore) 的结构接笔和清理方案已冻结。 |
| **可运行** | 本地上传、共享边界围面、复合填色、预览与回放。可下载工程、SVG、PNG、线稿和笔触外观。 |
| **设计中** | [独立对象与遮挡补全](docs/design/occlusion.md)。目标是移开刘海后仍能看到完整的眉毛。当前四层按绘制职责分组，尚不支持独立移动头发或导出分层 PSD。 |

<a id="start"></a>

## 快速开始

在 Linux 上准备 Python 3.11–3.13 和支持 C++17 的 g++。从仓库根目录运行以下命令。

```bash
python -m venv build/venv
source build/venv/bin/activate
python -m pip install -r requirements.txt
python -m src.studio.native
python app.py
```

打开 [本地创作台](http://127.0.0.1:7860/)，选择「快速提线 · CPU」和「均衡」，拖入一张 PNG、JPEG 或 WebP。CPU 版无需模型权重或外部生成服务。首次编译会在 `build/studio/` 生成本机动态库。

作品馆默认留空。把自己的静态图片放进一个目录，按[图库生成说明](docs/studio.md#gallery)批量转换。研究用的 32 幅第三方原画、预生成工程与模型缓存保留在本地。仓库附有[逐图统计](metrics/brush-studio.csv)。

## 三个可以检查的结果

| 数据 | 检查内容 | 结果 |
|---|---|---|
| [8 份 B6A 样本](src/line-art/strokes/compact/b6/pressure/gentle/alpha) | 文件指纹和编码往返 | 合计 7,100 笔，可用 `python verify.py` 核对 |
| [3 张局部裁切图](metrics/brush-restore.csv) | 对目标线稿的灰度 Dice | 平均 90.27%，合计 663 笔、3,099 个几何插值点 |
| [32 张全图](docs/studio.md#results) | 浏览器重绘与原图对比 | 平均 PSNR 27.55 dB，每图约 223 个 Fill、1,311 条内部辅助笔 |

三组数据的任务和分母不同。裁切实验使用了逐图调参和手工眼窗，全图指标来自冻结线稿与均衡填色，不能推断快速上传也会达到这些数值。笔序由成图推算。

## 阅读源码

| 入口 | 用途 |
|---|---|
| [app.py](app.py) · [web](web) | 本地服务、交互渲染、回放和导出 |
| [src/studio](src/studio) | 输入、笔触外观、围面、渐变、光影和工程验证 |
| [src/extract](src/extract) · [src/brush-gallery](src/brush-gallery) | 线稿实验、结构合并与共享边界求解 |
| [src/brush](src/brush) · [src/line-art](src/line-art) | 路径编解码、压力拟合和早期格式 |
| [examples](examples) · [metrics](metrics) | 独立交互原型和实验记录 |

发布或再分发前请阅读[数据与依赖说明](docs/studio.md#rights)。旧版设计、曾经否决的方案和论文条目都可从[文档目录](docs/README.md)找到。
