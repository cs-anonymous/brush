# Workflow-Aware 四层分解的代码与权重

2026-12-27 核查。已找到作者的展示仓库，尚未找到可公开验证的推理实现或训练好的四层模型。暂缓用该模型跑 32 张样例。当前对照页里的论文图片来自 PDF。

## 论文链接和实际仓库

- [论文 v2](https://arxiv.org/html/2603.14925v2)、[第一作者的论文列表](https://zty0304.github.io/publications/)和[主页配置文件](https://github.com/zty0304/zty0304.github.io/blob/main/pages/publications/publications.yaml)均指向 [Anime-layer-decomposition](https://github.com/zty0304/Anime-layer-decomposition)。匿名访问返回 404，原因未知。
- [同一作者的 Anime-layers](https://github.com/zty0304/Anime-layers) 对应[项目展示页](https://zty0304.github.io/Anime-layers/)。[README 源文件](https://github.com/zty0304/Anime-layers/blob/bcd2203ee314dd3179bb67dd22013757f3f49275/README.md?plain=1#L16-L25) 将旧地址注释掉，Demo Coming Soon 链接指向 `#`。唯一的模型链接是 Qwen 基座。
- [公开历史](https://github.com/zty0304/Anime-layers/commits/main/)截至 2026-04-04 的 `bcd2203`，仅见 main。25 次提交累计涉及 README.md、index.html 和 6 张 PNG。逐次核对两份文本的变更，没有发现额外下载地址。未见公开的 tag、[Release](https://github.com/zty0304/Anime-layers/releases)、fork 或提供下载地址的 issue。

## 交叉核查

|范围|核查结果|
|---|---|
|[第一作者的公开仓库](https://github.com/zty0304?tab=repositories)|逐个检查其余四个仓库的文件树。FlowLines 的训练和推理程序处理头发流线，FlowLines-web 为展示站，SGDraw 为场景图绘画，个人主页只提供论文信息、链接和配图。|
|[合作者主页](https://www.jaist.ac.jp/~xie/)和 [Live2D](https://github.com/Live2D)|未找到指向本论文推理包的发布入口。|
|[GitHub 标题检索](https://github.com/search?q=%22Workflow-Aware+Structured+Layer+Decomposition%22+in%3Areadme&type=repositories)|两个命中分别为作者展示仓库和 [Awesome 列表](https://github.com/ryugo417/Awesome-Layered-Visual-Generation)。后者重复旧链接。另查仓库名、论文编号、提示词片段、LSE、Qwen 与四层名称组合，以及 issue 和提交信息，未找到可验证的复现。|
|[Hugging Face 论文页](https://huggingface.co/papers/2603.14925)|关联模型、数据集、Space 均为 0。另查作者账号、项目名、全文和 [Qwen 基座适配器](https://huggingface.co/api/models?filter=base_model:adapter:Qwen/Qwen-Image-Layered)，未发现可确认属于论文的权重。|

GitHub 全站代码搜索和 grep.app 受到访问限制。ModelScope 只完成外部站点检索，未能从站内接口验证。无法排除未被索引、改名或需要授权的发布。

## 获得推理版本需要什么

论文 §4.1–4.2 在 Qwen-Image-Layered 上增加了可学习的四层语义嵌入和 LoRA。附录图 14 显示，直接给基座指定四层提示词仍会出现层序混乱。优先索取带这两部分参数的完整推理包，或对应增量权重和加载代码。拿到后先用一张图核对线稿、平涂、高光、阴影的顺序、透明度和混合方式，确认平涂能跨越阴影连续换色，再批量验证。

### 给第一作者的邮件草稿（未发送）

[Tianyu Zhang 的公开联系方式](https://zty0304.github.io/) · kusurizhang@gmail.com

**Inference release for Workflow-Aware Structured Layer Decomposition (arXiv 2603.14925)**

Dear Tianyu Zhang,

I’m working on an illustration editor and would like to evaluate your four-layer decomposition on 32 illustrations. In particular, I’d like to test whether the flat color layer lets us recolor a region while preserving its shadows and highlights.

The GitHub link in the paper currently returns 404. I found your Anime-layers project page, but could not locate the inference files. Is there an updated repository or an expected release date?

If a public release is still pending, would you be willing to share an inference script and checkpoint for evaluation, including the LoRA and learned layer semantic embeddings? A hosted demo would also help. I don’t need the training PSDs. Please let me know what usage terms apply.

Thank you for your time.

Best regards,

[Your name]
