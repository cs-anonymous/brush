# B4 · 稀疏线宽与纯字母位移

[对照编辑器](index.html) · [打包下载](B4.zip) · [逐图结果](metrics.csv) · [编码对照](codecs.csv)

选中星见雅第 53 笔。灰色是原来从输入墨迹拟合的 B3 线宽，绿色是 B4。两者沿同一条几何轨迹。拖动绿色节点或直接修改 W，下载后可用解码器重绘。编辑器允许手工添加额外节点，三节点上限只用于这次自动拟合。

![同一条路径上的两种宽度曲线](profile.png)

## VMV 2026 的笔宽在哪里？

[论文 §3.1 和图 3](https://igl.ethz.ch/projects/involution-stroke-vectorization/stroke-vectorization-via-involution-prediction-vmv-2026-gerstner-et-al.pdf)明确区分了十种画笔生成的输入和统一细线目标。[补充材料附录 C](https://igl.ethz.ch/projects/involution-stroke-vectorization/stroke-vectorization-via-involution-prediction-supplemental.pdf)在单线基准上还把输入与输出用相同线宽渲染后再比较。

- [画笔引擎 576–590 行](https://github.com/verven/InvolutionStrokeVectorization/blob/bba3ae3f874659893d0b62572d181d633ce4c3fe/dataset_gen/brushengine/brushengine.py#L576-L590)按给定的 size_profile 或起收笔阶段曲线插值，属于正向渲染。
- [生成样本 148–152 行](https://github.com/verven/InvolutionStrokeVectorization/blob/bba3ae3f874659893d0b62572d181d633ce4c3fe/dataset_gen/drawutils.py#L148-L152)将中心线目标统一设置为 0.4。论文描述生成目标为 0.5 px、模型输出约 1 px 的抗锯齿线。数值来自不同描述，均未将输入的逐点宽度作为回归标签。
- [推理入口](https://github.com/verven/InvolutionStrokeVectorization/blob/bba3ae3f874659893d0b62572d181d633ce4c3fe/main/main.py#L209-L236)输出拼接折线，[绘图函数](https://github.com/verven/InvolutionStrokeVectorization/blob/bba3ae3f874659893d0b62572d181d633ce4c3fe/main/plotutils/plotutils.py#L155-L175)默认 linewidth=1.0。上轮读取的是绘图前的路径，没有丢掉模型预测的宽度字段。

## 线宽

复用 B3 Smooth 的 7,100 笔和 44,871 个几何点。逐笔回到 B2 估宽，沿弧长采样 81 次并平滑，用局部中位数估计两端。比较恒宽、单调渐变、单峰加压三类候选。单峰位置在 25%、40%、50%、60%、75% 中选择，曲线使用保形三次 Hermite 插值。按突出两端的绝对误差加节点代价挑选。阈值是本轮工程选择，未经真人轨迹训练。小于 5 px 的笔画仅用恒宽，长度至少 10 px 且有三个以上几何点（含三个）才允许单峰。

|八图合计或逐图平均|B3 Smooth|B4|
|---|---:|---:|
|宽度值|33,228|11,850|
|宽度值多于几何点的笔数|1,202|0|
|平均每笔宽度值|4.68|1.67|
|与输入墨迹的 Dice|65.21%|64.22%|
|o200k_base Token|228,552|142,827|

3,725 笔恒宽、2,000 笔渐变、1,375 笔单峰。两档重绘的平均墨迹 Dice 为 91.96%。所有八图的输入 Dice 都有所下降。分数只衡量墨量重叠。长笔的多次提按、明暗和交叉处的真实宽度可能被抹平。单张图也无法分辨相同线宽来自压感、笔尖角度、速度还是笔刷映射。

## 格式与编码

```text
!!B4 960 4 8
**W	**G
5 40:12 6	400,800 jj Jj .aa_ _.AI
```

W 与 G 由一个 Tab 分开，每行独立。W 首尾为两端直径，中间用 百分比:直径。宽度除以 8 得像素。G 开头是绝对坐标，此后每个空格隔开的词是一个 x、y 增量对。坐标和增量除以 4 得像素。起点、宽度和位置仍用数字，位移里没有数字。

- 小写为正，大写为负，零写作下划线。绝对值按 Excel 列名的 1 至 26 进位。几个前导点就多读几位字母。每个分量的字母大小写必须一致。
- 示例中四步依次为 (+10,+10)、(−10,+10)、(+27,0)、(0,−35)。26 写 z，27 写 .aa，52 写 .az，53 写 .ba，702 写 .zz，703 写 ..aaa。−53 写 .BA。点号标明字母长度，避免把 .aa 看成两个 +1。
- 大模型生成时可逐词验证。每个移动词必须正好含两个分量，不接受半个进位、混合大小写或零长度移动。换行重置坐标，避免误差跨笔传播。分词长度和解析成功不等于模型绘画能力，尚无模型生成准确率测试。

固定 B4 的全部 W、坐标和路径，分别序列化，计入表头。以下为八份独立文本合计。未分组方案的位移之间无空格。

|增量写法|字节|Token|
|---|---:|---:|
|连续带符号十进制|310,553|218,353|
|原 B3 字母加数字|224,691|146,132|
|每个 + 额外加 26，大小写决定正负，按对分组|241,902|143,049|
|点号进位，按对分组，B4 采用|254,822|142,827|
|点号进位，不分组|224,141|133,324|
|Excel 字母，分量用逗号分开，按对分组|272,156|153,537|

点号分组只比重复加号少 222 Token。选用它主要考虑大位移的长度和按点校验。若优先少 Token，不分组可以再少 9,503 Token，但发生丢字符时更难定位。总节省 85,725 Token 中，82,420 来自稀疏 W，3,305 来自改写 G。

## 复现

下载包中用 `python tsv.py scores/8676015.brush check.png`，依赖 NumPy、SciPy 和 OpenCV。仓库内在本目录运行 `python experiment.py` 和 `python build.py`，另需 tiktoken。项目的 .brush 为可执行的文本画谱，与绘画软件笔刷预设不兼容。样本仅供本地研究，来源见[基线页面](../../README.md)。
