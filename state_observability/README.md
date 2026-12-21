# 第八轮复核指南

[可交互报告](第八轮实验报告.html) · [报告文本](第八轮实验报告.md) · [同点观测对照](同点观测对照.csv) · [历史预算速查](历史预算速查.csv)

## 输入与约束

在项目根目录保留相邻的 `state_trajectory`、`state_pilot` 和本目录。使用 Python 3.12.13、NumPy 2.5.5 和 Pandoc。本轮复算无需 GPU 或访问外部服务。软件回执的当前特征已随 `data/sw_now.npz` 归档。没有保存新的原文、模型思考过程、原始补丁或密钥。输入版本见[第七轮来源说明](../state_trajectory/README.md)与[第七轮清单](../state_trajectory/SHA256SUMS)。

- [Cui 等 TALES 轨迹](https://huggingface.co/datasets/ccui46/tale_suite_trajectories/tree/4303a43972e43af3dbd99735b5a8f16fcaaa860d) 按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 署名。使用前轮提取的四环境交互、分数及词汇投影，本轮生成分层遮蔽矩阵、历史统计和预测。
- [tarsur385 的 OpenHands 轨迹](https://huggingface.co/datasets/tarsur385/swe-verified-gemini3-flash-trajectories/tree/b5515d1dce40036633293b70477f0633b24593f7) 沿用[首轮归档](../state_pilot/README.md)的来源、哈希与 Apache 2.0 说明。仅需重建 `sw_now.npz` 时，先用原始 data.jsonl 的本地路径执行 `python3 -B prepare.py 路径`。读取时核对首轮 SHA-256、任务、样本、调用类型与配对数。程序仅解析数据，不执行日志里的命令。
- 本地使用第七轮已冻结的模型决策，严格重放 96 条工作区运行。没有向执行模型暴露新的信息。三组标签、运行和任务划分分别由 `verify.py` 复核。审计 CSV 中的哈希按程序顺序覆盖运行 ID、问题、步号、标签与折号。

## 复核次序

在本目录运行。原始摘要应在重算前检查。重新生成文件建议在独立副本执行。硬件、线性代数库和 Pandoc 版本会影响数值末位与字节摘要。复核已存的预测可只运行前两条命令。

```sh
shasum -a 256 --quiet -c SHA256SUMS
python3 -B verify.py
export VECLIB_MAXIMUM_THREADS=1
python3 -B prepare.py executions software public
python3 -B models.py executions software public
python3 -B robust.py executions software public
python3 -B tables.py executions software public
python3 -B compact.py executions software public
python3 -B refit.py executions software
python3 -B verify.py
python3 -B overview.py
python3 -B publish.py
```

`publish.py` 继承上一轮本地版式，嵌入预算 CSV 的数值，离线切换 65 个分层与三档容忍差。不支持脚本的阅读器仍可阅读正文和静态表。

## 文件与指标

- `data/{executions,public,software}.npz` 中 x0 至 x3 是当前新增块，Z 来自 t−1，G/R/F/P 后缀数字为截止 t−1 的窗口长度。G 与 R 在一步档不可用。长度大于一时 Z 仍只观察 t−1。只取某一固定长度下的组子集，不搜索各组混用不同长度的所有组合。七轮的 `B`、`C`、`V` 以列切分并重排。软件另从当次回执构造结构量和各 16 列有符号词袋。
- `results/*_inner.csv` 给出内折误差，`*_selection.csv` 给出外折实际采用的方案。`S2.3GRP` 指使用 S2 和前三步的 G、R、P。`S2.0` 无旧事件。`age`、`rise` 使用严格过去的九步。`words` 指 TALES 只加文本的旁路对照，不纳入共同参照。
- `*_pred.npz` 保存折外概率和折号，顺序同前轮。`*_risk.csv` 为分层误差，`*_tasks.csv` 为各题误差。`*_contrasts.csv` 中 delta=a−b。D 比较无旧记录与固定九步全集。D_best 比较无旧记录与可选子集。D_available 允许同时忽略新增观测。S0-S3 表示在相同样本上做两项增益的差。only 表示单加一组，drop 表示全集去掉一组，exclude 表示禁用后重选，groups 表示限制组数相对最佳的额外损失。
- `*_budgets.csv` 中 exact 固定当前层，available 允许选择更简单的层。common 用各层各长度中训练内选出的方案为所有格共同参照，within 使用本层可得的最佳选择。主预算表采用 available 与 common。训练过程中各分层共用同一组折外模型，分层只评估，不为各子群单独调参。区间只在对应表内同时覆盖。所有中文摘要均保留了分层标识。
- `*_robust*` 包括第七轮 L2 逻辑回归和固定宽度 128 的随机 ReLU 特征加岭回归。bridge 只在能观察到当前分数的条件下复现旧轮端点。`*_compact*` 为紧凑记忆及本地六字段替换试验。`*_noise.csv` 为五个种子的同维噪声对照。`public_templates*` 使用前轮合并模板并在拟合、评分和重抽中改用模板单位。`*_refit*` 保存 600 次重训与原始结果，重复任务副本不跨折，两个小样本组的预算上界不宜直接当作生产保证。
- 校验程序独立重算所有标签、每个检查点的历史涨跌计数，公开组每 41 个取一个、本地和软件组逐点在删除当前及未来后重建全部窗口统计。同时核验四层输入嵌套、旧特征列完全一致、内折预算选择、外折重拟合预测、预算误差及第七轮主结果衔接。
