# Brush 文档

[返回项目](../README.md) · [运行 Studio](studio.md) · [工程格式](format/studio.md) · [下一阶段设计](design/occlusion.md)

## 现在采用什么

| 想解决的问题 | 阅读入口 | 状态 |
|---|---|---|
| 如何上传、批量生成图库、回放和导出 | [Studio 工作流与评测](studio.md) | 已实现 |
| 单笔如何记录中心线、宽度与绝对起点 | [B6A 文件规范](format/b6a.md#文件规范) | 定稿 |
| 为什么选择这版接笔、删点与急弯处理 | [Restore 最终实验](history/restore.md#restore) | 线稿方案冻结 |
| 高斯软边、无墨区间、边表和渐变如何保存 | [brush-studio/1 工程格式](format/studio.md) | 当前实现 |
| 移开前景时，怎样露出完整的底层 | [从单张插画恢复可独立编辑的遮挡结构](design/occlusion.md) | 仅设计，待讨论 |

当前工程按绘制职责组织四层。下一阶段拟让每个可操作对象拥有独立的绘制内容。两者的区别见[眉毛与刘海示意图](assets/occlusion.svg)。

## 按任务回看历史

每份专题开头都列出了旧文件名和章节链接。需要查原版排版或当时的目录结构时，可查看合并前的 Git 快照 `9d15900`。历史文章中的「当前」「下一步」按当时的时间理解，工程实现以本页上表为准。

| 专题 | 合并范围 | 建议先看 |
|---|---|---|
| [差分插画与绘制过程](history/product.md) | 原首页、PROCESS | [差分补间](history/product.md#差分之间的笔画级动画)、[对象方案](history/product.md#process) |
| [早期画谱与转写](history/compact.md) | Compact Brush、B2、TSV、CLIP、线稿、转写和相关工作 | [B2](history/compact.md#b2)、[转写研究](history/compact.md#transcoda) |
| [提线与编码演变](history/encoding.md) | 线稿对照、VMV、B3、B4、B5、B6、压力拟合 | [VMV](history/encoding.md#vmv)、[宽度量化](history/encoding.md#pressure) |
| [密集线条与矢量化基线](history/extraction.md) | EXTRACTION、FLOW、SCALES、PRIOR | [交叉处断笔](history/extraction.md#flow)、[多尺度](history/extraction.md#scales) |
| [软笔、清理与结构接笔](history/restore.md) | FUSION、SPLAT、BRUSH-GAUSS | [早期高斯曲线](history/restore.md#splat)、[联合拟合](history/restore.md#重描线的联合拟合) |
| [色块、拓扑与共享边界](history/fill.md) | COLOR、FILL、TOPOLOGY、PAINT、SHARED、LAYERED | [共边编辑](history/fill.md#shared)、[复合 Fill](history/fill.md#layered) |
| [底色、阴影和高光](history/shading.md) | SHADING、WORKFLOW-RELEASE、LIGHT、FAIR、REFINED | [四层基线](history/shading.md#light)、[局部柔光](history/shading.md#refined) |

## 证据与复现

- [文献调研与 BibTeX](research/README.md) 汇总提线、矢量化、绘画过程、对象补全和差分补间研究。
- [逐图数据](../metrics) 保留各实验的原始表格。[评测口径](studio.md#results)解释当前结果和三组样本的差别。
- [B6A 设计与实验](format/b6a.md) 保留原 DESIGN 的方案演变、样本来源和下游设想。旧版线稿子目录保留 README 入口，素材来源和许可仍放在[样本目录](../src/brush/samples)。
- 命令默认从仓库根目录执行。旧实验中标注「本地」的路径是输出位置，通常依赖未随仓库提供的输入和缓存。
