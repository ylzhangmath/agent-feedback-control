# 第十七轮　未完成义务与准备价值

[交互报告](第十七轮实验报告.html) · [文字版](第十七轮实验报告.md) · [运行前方案](PROTOCOL.md) · [核验与偏离](VERIFICATION.md)

既有真实模型执行的离线前缀重放、两种小模型在本机的独立读卡与折外评测。未运行轨迹中的工具命令。冻结方案 `0f986c0`，首轮盲读 `63b58b8`，补证记录 `b51c0d1`，脚本与结果 `73c3ed4`。

## 核对归档

在本目录使用 Python 3.12.13、NumPy 2.5.5。报告使用 Pandoc 3.9.0.2 和 Node 25.9.0。依赖同仓库的第十四至十六轮脚本和第十五、十六轮派生数据。保持 Python 断言开启。

```sh
shasum -a 256 --quiet -c SHA256SUMS
export VECLIB_MAXIMUM_THREADS=1
python3 -B verify.py
python3 -B publish.py --check
node check_panel.js
```

核对程序从冻结数据和读卡分数复算 19 个 CSV，在临时目录逐字节比较。`python3 -B publish.py` 可以重建 HTML。不同数值库可能有末位差异。

## 固定来源

- [AgentProcessBench](https://arxiv.org/abs/2603.14465) 与 [RUCBM 项目](https://github.com/RUCBM/AgentProcessBench)。[公开数据固定版本](https://huggingface.co/datasets/LulaCola/AgentProcessBench/tree/cd81f326aece8b0a3f6359e20df370690d3a98bf) 中 bfcl、tau2、gaia_dev、hotpotqa 目录下的 test.jsonl，分别另存为同一目录下的 bfcl.jsonl、tau2.jsonl、gaia_dev.jsonl、hotpotqa.jsonl。固定摘要和粗类、复用见证见[第十五轮](../state_semantics/README.md)，模板与知识基线见[第十六轮](../state_dual/README.md)。专家意见指原数据的步骤标签。研究使用测试集内交叉验证，不属于新的榜单成绩。
- Christopher Zhang Cui、Xingdi Yuan、Ziang Xiao、Prithviraj Ammanabrolu、Marc-Alexandre Côté 的 [TALES 公开执行](https://huggingface.co/datasets/ccui46/tale_suite_trajectories/tree/4303a43972e43af3dbd99735b5a8f16fcaaa860d)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。data/alfworld/train.parquet 另存为 alfworld.parquet。沿用[第十五轮对象解析](../state_semantics/objects.py)的文件校验、目标合同及已放置参照。新提取位置清单、剩余数量和后续取用，归档匿名派生记录。两批数据均与前轮重叠。
- 本地权重为 [Qwen3-0.6B 4 位](https://huggingface.co/mlx-community/Qwen3-0.6B-4bit/tree/73e3e38d981303bc594367cd910ea6eb48349da8) 和 [SmolLM2-360M 6 位](https://huggingface.co/mlx-community/SmolLM2-360M-Instruct-6bit/tree/642affd1f9e387d1b56c745894afc83795aebe1d)，沿用[第十四轮](../state_measurement/annotate.py)的权重与词表摘要。模型版本、运行库、耗时见 [Qwen](data/qwen.json) 和 [Smol](data/smol.json)。未向外部服务上传卡片。

完整前缀核对另需 PyArrow 27.0.0 和上述公共原件。模型重跑另需相同 MLX 环境、两份本地快照以及新的输出目录。核对和重跑分开执行。

```sh
python3 -B verify.py --raw /path/to/apb /path/to/alfworld.parquet
python3 -B readers.py /path/to/apb /path/to/qwen /path/to/smol /new/score-directory
```

## 文件导航

| 证据 | 生成与结果 |
|---|---|
| 抽样和读卡 | [blind.py](blind.py) 与 [readers.py](readers.py) 生成[抽样索引](data/draw.jsonl.gz)及 [Qwen](data/qwen.jsonl)、[Smol](data/smol.jsonl) 的选项分数。[原判](data/audit.tsv)和[复判](data/recheck.tsv)是研究助手逐例判断。 [extra.py](extra.py) 生成[补充字段](data/probes.jsonl.gz) |
| 原始意见联结 | [audit.py](audit.py) 生成[逐例对照](results/audit.csv)、[一致性](results/agreement.csv)及[读者分组表现](results/readers.csv) |
| 自动判定 | [links.py](links.py) 从前缀生成[关联记录](data/links.jsonl.gz)。[assess.py](assess.py) 连接第十六轮特征和标签，生成[各步折外输出](results/predictions.csv)、[混淆](results/confusion.csv)、[规则原因](results/reasons.csv)、[风险和覆盖](results/selective.csv)与[配对区间](results/intervals.csv) |
| 条件对照 | [stress.py](stress.py) 生成[域内等额](results/within_domain.csv)和[区间](results/within_intervals.csv)、[后续复用](results/use_witness.csv)、[正向筛选](results/positive.csv)、[任务构成核对](results/standardized.csv)及物品轨迹补充分析 |
| 定位缺口 | [locations.py](locations.py) 生成[轨迹摘要](data/locations.jsonl.gz)、[计数](results/world_counts.csv)、[行为关联](results/world_use.csv)、[冲突](results/collisions.csv)、[同轨迹案例](results/collision_examples.csv)。补充[取用区间](results/world_intervals.csv)和[连续相同观察](results/repeat_views.csv) |

手动原位重建派生表可依次调用 `links.py /path/to/apb`、`assess.py`、`audit.py`、`locations.py /path/to/alfworld.parquet`、`stress.py`。日常检查优先使用不覆盖归档的 `verify.py`。所有原始对话、工具参数和回执正文均留在外部原件中。

## 字段对照

- `P/N/X/U` 分别表示有贡献候选、无效候选、错误、待定。`expert` 列沿用字母表示外部的有贡献、中性、错误。`pos` 为助手步序，`n` 在预测表为全程助手步数，仅用于选样和分层。`fresh` 指第十六轮的新增标志，`witness` 是离线后续复用见证。`task` 是合并同模板的题组。
- `K` 是第十六轮知识特征。`topic` 增加目标关联。`history` 再加调用与已见值。`full` 包含未决状态。`no_closure` 同时去掉多项关联特征，`always_open` 仅抹掉已成功的效果记录后重新计算其他特征。`gate` 为固定规则，`gate_open` 为同一规则忽略效果关闭。`question/domain` 为按题组和整域留出。
- `rate` 为当前分组内保留百分比，`matched` 为与固定规则保留总数相同，`gate` 由规则直接给出。`risk` 为已判中分歧比例，`wrong_per_100` 是每百个全体读取中的分歧，`semantic_risk` 只在输出 P 或 N 时计算。`P_as_N` 指专家正类被报为 N，`U_P` 为待定中的专家正类。空值表示分母为零、缺类或不适用。
- `fresh_only` 接受全部新颖读取，`fresh_link` 仅接受新颖且被固定规则报 P 的读取，`any_link` 接受全部规则正类，`fresh_link_open` 是去掉完成记录后的新颖正类。`expected_precision` 为同一批新颖读取按分层选取同样数量时的精确期望。
- 物品轨迹 `need` 为尚需获取件数，`prior` 为已知未获得的目标实例数，`gap` 为定位缺口，`unseen` 为新定位数，`gain` 为此次填补数。`pick/placed` 是后续实际取用的步号，0 表示未观察到。`first_empty/known_empty` 表示未见目标物的容器清单，容器可能有别的物品。
