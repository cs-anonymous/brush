# CLIP 矢量线稿与 Compact Brush

在本目录运行，依赖见 requirements.txt。Python 需支持 sqlite3.Connection.deserialize。

```sh
python clip_brush.py ../七七札clip.zip results-clip/七七札clip --width-scale 0.62
python check_clip.py
python tsv.py results-clip/七七札clip/112-fine.brush /tmp/forehead.png
```

输入可用单个 .clip 或只含一个工程的 ZIP。用 --layer 112 指定图层。程序读取 CSFCHUNK 的 SQLite 数据库和外部块，按 VectorObjectList 关联图层。支持已知的普通样条记录，头长 88 或 92、点长 88；实际验证的是头长 88。依据 [clipfile-rs 格式研究](https://github.com/Aodaruma/clipfile-rs/blob/main/docs/vector.md)。未知布局报错。无矢量对象时仅写清单。隐藏图层分别导出，不能把四张符纸叠作一幅。这里不模拟蒙版、图层合成、笔刷纹理、透明度和笔压。

B2K 使用 .brush 文本。W 记录直径，单位为 1/8 像素，点号沿用上行。G 的 k 表示按控制点序号均匀插值的三次样条，! 标出角点，z 连接回起点。角点分段求自然样条，无角闭环求周期样条。位置以 960 方形画布为基准，每像素单位数由表头指定。每条已保存路径占一行，不代表未经编辑的落笔历史。

## 检查结果

- [七七符纸](https://booth.pm/ja/items/4831175)有四层，69 路径，775 点。只有額图层在文件预览中可见。作者限定原神二创并禁止二次分发，实验产物保留在本地，不将此样本列入训练集。
- [八重神子](https://booth.pm/ja/items/3688593)有 241 条图层记录，VectorObjectList 为空。仅凭線画名称无法获得轨迹。
- [流萤](https://booth.pm/ja/items/6374886)有 55 条图层记录，是上色模板，没有矢量对象表。

[对照图](results-clip/七七札clip/comparison.png)从左至右为工程预览、半像素档解码和绝对差异的反色图。对照采用 250 × 650 的原预览和还原到同尺寸的灰度覆盖率。按 o200k_base 统计整份文本。通过观察该预览选择线宽乘数 0.62 和样条近似方式，属于同图校准。默认乘数为 1。其他三层未独立校准。

|額图层|路径|Token|墨迹 Dice|
|---|---:|---:|---:|
|原生，每像素 1 单位|17|1151|85.11%|
|原生，2 单位|17|1361|87.19%|
|原生，4 单位|17|1606|87.68%|
|原生，8 单位|17|1645|87.33%|
|预览二值化、骨架追踪 B2|29|6734|87.68%|

## PNG 转写实验

[三阶段研究方案](TRANSCODA.md)采用合成监督、真实图伪标签筛选和少量真值微调。交叉点配对网络可作对照。推理阶段直接由小模型输出画谱。
