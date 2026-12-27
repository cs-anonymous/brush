# Compact Brush · 黑白线稿

[六幅同人插画与漫画对照](results-lines/index.html)

## 评测边界

提取阶段从 Danbooru 索引对应的预览图（星见雅为原尺寸 PNG）生成黑白线稿。作者标签、作品链接、索引编号和逐图设定的提取阈值见对照页。作品权利归原作者，样本仅用于本地研究对照。三格插画来自 Pixiv，其余来源各异。

长边缩放到 944 像素，在灰度图上用 13 × 13 椭圆核做黑帽变换，提取比周围深的细笔迹。去掉小于 3 像素的连通域，居中放入 960 × 960 白底。保存的 source.png 是独立的二值参照，可先人工审查、修线，再编码。提取可能漏掉浅线，误收阴影、文字或签名，也无法推断被遮挡的线。Dice 不评价提取质量。

编码阶段只读取 source.png。对墨迹骨架按端点和交叉点拆段，简化中心线，结合距离变换和局部墨量估计直径。交叉点可能把一笔分成多行，不能据此推断原作笔顺、压感或笔数。固定黑色圆笔，白纸。W 是像素直径，点号继承上一行。G 是半像素单位的坐标序列。以 s 开头时首点绝对，后续字母对表示横纵增量，小写正、大写负，a 至 z 为 1 至 26，下划线为零，数字坐标仍是绝对位置。

解码阶段只读 TSV。render.png 的灰边是抗锯齿覆盖率。小于 128 记黑得到 binary.png。两项 Dice 都用两倍重叠墨量除以两图墨量之和，分别按实际覆盖率和二值墨迹计算。diff.png 仅显示二值不一致处。Token 按 o200k_base 含表头计算。两项都是几何指标，感官评价留给独立盲评。

## 复现

在本目录执行以下命令。依赖见 requirements.txt。第一行可换成任意本地彩色插画或线稿。第二行复用已保存的参照。

```sh
python lineart.py demo --input illustration.png --threshold 45
python lineart.py results-lines/8676015
python tsv.py results-lines/8676015/score.tsv /tmp/decoded.png
python line_gallery.py
```

## Wacom 原始笔画对照

在本目录安装 requirements.txt 中的依赖后运行

```sh
python native_brush.py samples/will/eiffel_tower.will demo-native
python native_brush.py samples results-native --compare
```

仅适用于 benchmark.load 支持的圆笔 WILL / UIM。输入应是纯笔画作品，所有笔画统一为不透明黑色，忽略颜色和透明度。每个源笔画按文件遍历顺序输出一行，保存轨迹和线宽近似值。画布归一化到 960 × 960，不保存原始压力、倾角、图层或设备时间。

[20 份结果](results-native/metrics.csv)使用同一个黑笔渲染参照。直接拟合采用 grid 3、容差 0.45。对照组将参照以 128 为界二值化，再运行 lineart.encode，容差 0.55。两组均用抗锯齿解码图计算墨迹 Dice。未对齐质量或搜索最优参数。两组差异包含拟合和宽度估计的影响。原始样本来源见 [Wacom 样本说明](samples/README.md)。

[铁塔分段示意](results-native/eiffel_tower/segments.png)左侧为原笔画，右侧为位图追踪。五种标记色按行循环，仅用于观察分段。实际 TSV 只使用黑笔。
