# 第十六轮　基于交付和知识变化的进展度量

[交互报告](第十六轮实验报告.html) · [文字版](第十六轮实验报告.md) · [运行前方案](PROTOCOL.md) · [核验和偏离](VERIFICATION.md)

本轮复用真实模型执行记录，离线比较可见前缀上的状态度量。冻结方案 `2510d8a`，派生数据、实验脚本和结果 `c81a0b8`。不执行外部轨迹中的命令，不调用远程模型。只发布压缩的无文本观测、数字、类别和标识。

## 复核

在本目录执行。已验证环境为 Python 3.12.13、NumPy 2.5.5。网页使用 Pandoc 3.9.0.2、Node 25.9.0。核心实验依赖同一仓库的第七、十一、十四、十五轮文件。不要用 `python -O` 关闭断言。

```sh
shasum -a 256 --quiet -c SHA256SUMS
export VECLIB_MAXIMUM_THREADS=1
python3 -B verify.py
python3 -B publish.py --check
node check_panel.js
```

`verify.py` 在临时目录重新拟合、回放并逐字节核对 14 张表。网页通过 `python3 -B publish.py` 重建。不同平台的数值库可能带来末位差异。完整复核另需 PyArrow 27.0.0 和下述外部原件。

```sh
python3 -B verify.py --raw /path/to/apb /path/to/textworld.parquet
```

## 来源

- [AgentProcessBench](https://arxiv.org/abs/2603.14465) 与 [RUCBM 项目](https://github.com/RUCBM/AgentProcessBench)。[固定数据版本](https://huggingface.co/datasets/LulaCola/AgentProcessBench/tree/cd81f326aece8b0a3f6359e20df370690d3a98bf) 下 bfcl、tau2、gaia_dev、hotpotqa 的 test.jsonl 各 250 条，分别另存为同目录下的 bfcl.jsonl、tau2.jsonl、gaia_dev.jsonl、hotpotqa.jsonl。沿用[第十五轮](../state_semantics/README.md)的 SHA-256、词典、观测基线、标签及模板分组。复用公开测试数据做交叉验证，不作新榜单成绩。数据条款见上游。
- [第十四轮帧适配器](../state_measurement/frames.py)从[第七轮的执行](../state_trajectory/executions.jsonl)和[第十一轮的执行](../state_versioned/data/live.jsonl)回放，逐步与[既有过程参照](../state_measurement/results/trace.jsonl.gz)核对。
- Christopher Zhang Cui、Xingdi Yuan、Ziang Xiao、Prithviraj Ammanabrolu、Marc-Alexandre Côté 的 [TALES 轨迹](https://huggingface.co/datasets/ccui46/tale_suite_trajectories/tree/4303a43972e43af3dbd99735b5a8f16fcaaa860d)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。data/textworld/train.parquet 另存为 textworld.parquet。使用[第七轮摘要](../state_trajectory/sources.py)核验，派生配方读取、得分、终局索引和匿名标识。与第七轮轨迹重叠，和第十五轮的 ALFWorld 属于不同环境。

## 文件与口径

| 文件 | 内容 |
|---|---|
| [observe.py](observe.py) · [prefix](data/prefix.jsonl.gz) | 可见回执转成当步和历史变化特征，逐条可按 `rid,i` 与上一轮拼接。未保存事实正文 |
| [evaluate.py](evaluate.py) · [预测](results/predictions.csv) | `pos` 是助手步次，`n` 是总步数，仅用于筛选。`task` 是合并同模板后的题组，`question` 是折号，`domain` 是整类留出组 |
| [性能](results/performance.csv) · [按类](results/classes.csv) · [区间](results/intervals.csv) | `score` 为主指标，`macro` 覆盖全部类。`actual` 为可核对参照数，`hit` 命中，`emit` 是所有报出，`unverified` 是其中未细分数。精确率按可核对部分计算。`floor,ceiling` 是考虑已知专家粗类的全量相容界 |
| [混淆](results/confusion.csv) · [分布](results/profiles.csv) | 矩阵行为实际标签，列为预测。步骤表和分布表里的 Y、K 仅是两组特征的粗标志。`neg` 单列首次否定 |
| [reading.py](reading.py) · [限定读取](results/read_only.csv) · [区间](results/read_intervals.csv) | 事后只留非错误读取，重新拟合中性与正类二分类。`fine` 的正类仅限准备，`coarse` 包含全部有贡献的读取 |
| [controlled.py](controlled.py) · [步骤](results/workspace_steps.csv) · [分布](results/workspace_profiles.csv) · [遗漏](results/workspace_misses.csv) | `plus,minus` 为主动作新增与丢失验收，K 为新确认的凭据，`component` 为正确必要组件的首次落实或修正，`conflict` 为重开或不符合要求的写入 |
| [cooking.py](cooking.py) · [配方事件](data/cooking.jsonl.gz) · [计数](results/cooking_counts.csv) · [明细](results/recipes.csv) · [比较](results/cooking_contrasts.csv) | `scope` 区分整条日志和首局，`h` 是跟踪窗口。`rise` 为空表示该事件不符合窗口或当前步条件。不能把不同窗口或范围相加 |

直接意见编码 0 错误、1 中性、2 有贡献。细分编码 −1 待定、0 推进、1 准备、2 中性读取、3 错误。未定仅指缺参照，分类器没有训练拒判类。预测列名按“划分_目标_方法”组合。空分数表示缺所需类别。

方法名 `base` 为共同基础，`role` 增加读写角色，`Y`、`K`、`YK` 分别加交付、知识、两者。`role_Y` 补读取角色，`role_K` 补写入角色。`current` 为两维当步，`changes` 为基础加两维变化，`current_dy` 与 `current_dk` 为两维当步加单侧变化。`old` 沿用第十五轮的 21 项联合特征，`old_YK` 再加两维。各列允许信息重叠，维度数和正则化后的有效权重不同。

如需原位重新生成表格，按顺序运行 `observe.py /path/to/apb`、`evaluate.py`、`reading.py`、`controlled.py`、`cooking.py /path/to/textworld.parquet`。日常核对优先使用不覆盖归档的 `verify.py`。
