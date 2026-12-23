# 第十九轮　候选状态对趋势预测的增量

[交互报告](第十九轮实验报告.html) · [文字报告](第十九轮实验报告.md) · [方案](PROTOCOL.md) · [第十八轮接口](../state_framework/状态度量框架-v2.0-rc1.md)

方案 `1a986ae`，新题、轨迹与输入 `8126301`，预测与核对 `3d8a8ed`。既有反馈控制仓库的相邻目录是依赖。研究固定执行下的概率预测，没有从检查点实施干预。

## 复核

在本目录用 Python 3.12.13、NumPy 2.5.5，保持断言开启。重建交互页需 Pandoc 3.9.0.2、Node 25.9.0。读已有轨迹不需要联网或 GPU。

```sh
export VECLIB_MAXIMUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
shasum -a 256 --quiet -c SHA256SUMS
python3 -B verify.py --full --replay
node check_panel.js
```

`verify.py` 重放选择、动作和产物，截断检验完整与混合前缀，核对标签、检查点键、独立聚类和误差。`--replay` 在临时目录用原轨迹重做四折与新题留出，比较全部派生表（墙钟成本除外）。浮点库和压缩库不同可能有末位差异。`--full` 核对 HTML 与归档散列。Node 以模拟 DOM 遍历交互逻辑，未测试浏览器排版。

## 数据及计算

- `live.py` 只在需新采集时使用。新题按第七、十、十一轮的机制生成。A 每类编号 100–107，B/C 键另含轮次及机制。模型元数据、权重和分词器散列见 [policy.json](data/policy.json)。本机 MLX 仅对工作卡的五个候选字母打分，批量最多八题，保留 716,406 个输入词元对应的计数、提示摘要和分数。Apple GPU 约 340 秒。可在移除新轨迹的独立副本中使用 `python3 -B live.py /path/to/qwen`，已有键自动跳过。重新推理不承诺跨机器逐位一致。
- `streams.py` 对接[第十八轮状态机](../state_framework/engine.py)及[前缀适配器](../state_framework/runs.py)。A 的动作记录按提示散列、词元数、五分数、索引、选项、回执和工作区散列排列，B/C 沿用原结构。C 混合通道调用[相容枚举](../state_framework/missing.py)，上一步不可见值不会用真实状态填补。集合界只作可证信息，未知值用显式缺失通道或有定义的缺省配置。
- 公开数据来自[第七轮归档](../state_trajectory/PUBLIC.md)与[第十五轮槽位提取](../state_semantics/objects.py)。如持有对应三份原始 parquet，可用 PyArrow 27.0.0 运行 `python3 -B provenance.py /path/to/parquet-folder` 校验全文件 SHA256、分数上限和终值。归档预测无需 parquet。公开回执错误为原正则代理，动作大类为原首词分类。
- `design.py` 只读当前字段和上十步。动作组含操作构成、准备与待定，重复组含周期命中和损害或拒绝，变化组含新增、丢失与缺失。过去不足时用已有长度，顺序组左近右远、尾部补零。当前诊断是已递推的记忆。不同来源的字段、单位及缺失率不同。
- `risk.py` 用训练权重均值、标准差下限 0.05、标准化后截到 ±6，移除训练内恒定列。Newton 求解，若训练仅一类则回退到平滑常数，实际只出现在 O 回退单一折。概率截在百万分之一和一减百万分之一之间。四折按固定散列排列任务轮分。`experiment.py` 在原位重写实验结果，`cost.py` 另测每组至多 1,000 个具有十步历史的位置。复核优先用临时目录版本。
- 执行者、首次合格点分层及概率和检查属于主表后的描述复核，未换模型或重选检查点。顺序组比较六个事件通道，未保存原始自然语言。未按执行模型整组留出，不能将按模型分层视作域外验证。未继承前轮未来标签作为输入。

## 表格索引

|文件|键与解释|
|---|---|
|[新题](results/new_runs.csv) · [样本](results/samples.csv)|A/B/C 新执行，M 复用 C。xA/xB/xC 用其他两组训练。O/S/X 为公开四折，train_only 为独占训练点|
|[风险](results/risk.csv) · [配对](results/effects.csv)|part、target、view、model 或 base/ rich。n、yes 是原始点数，rate、均值、风险和 ECE5 均簇等权。delta 为 base 减 rich，lo/hi 为配对区间，wins 为有正改善的簇数|
|[训练](results/fit.csv) · [特征](results/features.csv)|折号、筛选后特征数、迭代与正则。候选宽度含恒定列。only 为单加，no 为删项，detail 加事件 ID，strong 为较强正则。with_scope 与 with_license 分离是否发生写入及许可读数|
|[校准](results/calibration.csv) · [一致性](results/coherence.csv)|五个等宽档，空档省略。概率之和超过 1 用百万分之一容差。三个终点分别拟合|
|[任务簇](results/clusters.jsonl.gz) · [逐点](results/points.jsonl.gz)|前者保存各模型簇内误差，后者为新题及变体的主要概率，键为 part、rid、k、target。不可用项不填值|
|[分层](results/strata.csv) · [成本](results/cost.csv)|actor 按模型，first 每条执行首个合格点。计时为本地微秒，JSON 体积与模型输入字节分列|

P3/P10/P20 为进展，R3/R10/R20 为回退，any_loss 为十步内任一步丢失，T 为终局，ever 为随后曾达标，frozen 为冻结当前要求，expiry 为窗及终点时未交付算零。early/middle/late 按 floor(3×(k−1)/上限) 分段。C/M 的 joint 与 other 仅用于相同可判子集和其余子集分层，未供预测器使用。
