# 第十三轮　诊断充分性与控制充分性

[完整研究报告](第十三轮实验报告.html) · [控制决策与六步回放](控制决策与六步回放.html) · [运行前协议](PROTOCOL.md) · [复核记录](VERIFICATION.md)

交互页包含 1,728 个混合故障检查点，六种策略和 0 至 10 单位总预算。可以切换是否允许冗余、是否要求同时判全历史，再逐次付费、执行指令。每题浅蓝色的三个切点另有四条六步模型轨迹。两页均能离线阅读。

## 离线复核

从仓库的 `state_control` 目录运行。需要相邻目录第十二轮 [feed.py](../state_observation/feed.py)、[policy.py](../state_observation/policy.py)、[参考表](../state_observation/results/trace.csv)、[核查程序](../state_observation/check12.py)，第十一轮 [workspace.py](../state_versioned/workspace.py) 与 [冻结记录](../state_versioned/data/live.jsonl)，以及它们原有的仓库依赖。实测 Python 3.12.13、NumPy 2.5.5。报告排版另用 Pandoc 3.9.0.2 和第七轮 [模板](../state_trajectory/report.html5)，交互逻辑测试用 Node 25.9.0。

```sh
shasum -a 256 --quiet -c SHA256SUMS
python3 -B verify13.py
python3 -B replicate.py
python3 -B -c 'from publish import verify_pages; verify_pages()'
node viewer_test.js
```

[replicate.py](replicate.py) 在临时目录创建相邻依赖的链接，复制本轮脚本和 [冻结模型分数](data/scores.jsonl)，从第十一轮执行重建全部 18 个派生结果，逐字节比较。无需 GPU 或网络。不同环境中的浮点输出可能有差异。要在项目副本里重建数据和页面，可依次执行以下命令，会覆盖同名结果。

```sh
export VECLIB_MAXIMUM_THREADS=1
python3 -B forks.py
python3 -B experiment.py
python3 -B verify13.py
python3 -B analysis13.py
python3 -B mechanisms.py
python3 -B publish.py
node viewer_test.js
```

## 模型分叉与重新采样

[forks.py](forks.py) 复原原始前缀，施加四条不同的指令，在相同的外部日程和按任务、轮次确定的采样随机数下，重新生成六次工具选择。复用第九轮 [推理后端](../state_alignment/inference.py) 及第二轮 [权重校验](../state_branches/policy.py)。本次使用本机同一份 Qwen3-0.6B-4bit、Metal GPU 和 MLX，温度 0.85，候选为 A 至 E。版本与文件散列见 [model.json](data/model.json)。不运行任何模型返回的代码。

只在不带 `data/scores.jsonl` 的独立项目副本中需要重新采样时，使用 `python3 -B forks.py /path/to/local-model`。提供模型路径时脚本按输入散列补足缺失分数。相同提示共用一次模型推理，在不同轨迹中的选择仍分别使用各自任务与轮次的随机数。没有路径时仅用已归档分数重放。复算成功不代表更换设备仍能得到逐位相同的模型分数。

## 程序与数据

- [control.py](control.py) 中 `Problem` 只接收可见输入。`Command` 用当前条款的明确模式和替换计划的明确目标表示动作。`Tree` 负责最低总费用与停止规则。真实回执在 `Archive` 中隔离，只有执行付费查询后才返回对应分组。
- [experiment.py](experiment.py) 生成同点控制对照及六个故障通道。主分析的 `key,k` 对应上一轮同一切点。阶段 1 至 3 各 12 轮。条款序号从 0 起，轮次从 1 起。诊断依次为 D、O、R，问号为未知，点为不适用。
- [verify13.py](verify13.py) 用独立集合搜索、模拟执行和完整前缀核对。 [analysis13.py](analysis13.py) 用整题配对重抽汇总，种子 134008。 [mechanisms.py](mechanisms.py) 补充免费信息和原条款优势持续时间的检验。 [publish.py](publish.py) 从 [报告原稿](第十三轮实验报告.md) 与 [交互模板](viewer.in) 生成页面。

| 数据 | 主要字段或含义 |
|---|---|
| [points](results/points.csv) · [strata](results/strata.csv) | `diagnosed` 为初始诊断已判全，`safe` 为存在共同合格动作，`exact` 还要求无冗余。`oracle` 为完整状态最低费用的明确指令 |
| [policies](results/policies.csv) · [costs](results/costs.csv) | `guarantee` 为该树最坏费用，`q` 为观测费，`intervention` 为动作费，`excess` 为比完整状态最低动作费多付的量，`diag_after` 为付费后干预前的诊断。`stop_only` 只包含可立即执行的点 |
| [budgets](results/budgets.csv) | 按该策略最坏总价事前筛选可承诺的点。`withheld` 为暂缓数量。费用仅累计已承诺点，不把未执行当成功 |
| [channels](results/channels.csv) · [profiles](results/profiles.csv) | `ordered` 与 `shuffled` 为完整通道，`loss`、`delay`、`mixed`、`control` 分别为丢失、延迟、混合及集中丢失变更和计划回执 |
| [price_paths](results/price_paths.csv) · [prices](results/prices.csv) | 观测或干预价格整体乘三。`cheaper` 标记已有共同合格动作但等权目标下继续查询严格更便宜的情形 |
| [witnesses](data/witnesses.jsonl) | 成对反例。`fill` 顺序与 `gaps` 一致，`allowed` 对应给定冗余上限的合格指令，99 为不限制 |
| [extra_paths](results/extra_paths.csv) · [extra](results/extra.csv) | 额外免费信息，只作控制充分性反事实检验。`GLJ` 为有效目标、现行计划及本步后的本条款读数。`guaranteed_*` 要求所有可能回答均可执行 |
| [branches](data/branches.jsonl) · [重放校验](results/replay.json) | `generated` 逐次记录输入散列、选项下标、动作及产物散列，分数按输入散列查找 |
| [followup](results/followup.csv) · [curves](results/curves.csv) | `h` 为干预后的相对步数，`passed` 为符合条款数，`legal` 为计划合法，`complete` 还要求八条均符合，`local` 同时要求计划和原操作条款在该步合格。`delta` 是相对保持的条款合计差值 |
| [persistence](results/persistence.csv) | 仅含立即多通过一条的 70 个点。`h0` 至 `h6` 为原条款通过指示之差，`first_loss=7` 表示观察期内仍领先 |
| [paired](results/paired.csv) | 族内整题配对百分位区间。`save_vs_*` 使用对照费用减主策略费用，再除以对照费用。后续影响使用每点相对于保持的平均差 |

策略 `safe`、`plus2`、`plus1`、`exact` 对应允许冗余无限、2、1、0 的最坏费用树。`mean` 与 `mean_exact` 为等权平均费用树。`joint` 额外要求判全诊断，`first` 先运行第十二轮诊断树再求控制，尾缀 `_exact` 表示禁止冗余。`oracle` 是免费知道全状态的对照，`bulk` 有缺口就全查，`skip` 跳过缺失强行下令，`keep` 保持不变。`fix`、`plan`、`both` 分别为修条款、换计划和同时执行。
