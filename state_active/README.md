# 不确定性与主动验证实验

[第五轮报告](第五轮实验报告.md) · [实验设计](PROTOCOL.md) · [上轮背景](../state_evidence/第四轮实验报告.md)

## 单步决策工具

在本目录使用 Python 3。程序只读取实验数据，输出建议，不会替用户改文件。输入必须是本实验的已修改公式、仍然可信的同一目标和参考版本。实际产物、目标、参考或验证方法更换时不能直接沿用历史。输入域只允许 1 至 128 中排除独立终验样例后的 122 个值。

```sh
python3 -B recommend.py --left 4 --prior 90
python3 -B recommend.py --left 2 --prior 50 --seen 39=pass
python3 -B recommend.py --left 2 --prior 50 --seen 97=pass
python3 -B recommend.py --left 2 --prior 10 --flip 5 --seen 71=fail
python3 -B recommend.py --left 6 --prior 50 --reserve 25
```

- left 是扣除 I、D 和已执行检查后的剩余步数，取 0 至 6。prior 是历史证据前的错误率百分数，取整数 1 至 99。
- seen 接收同一证据链上的一个或多个输入和回执。pass 表示相符，fail 表示不符。flip=5 用于每次回执独立有 5% 概率翻转的实验。reserve 可取 0、10、25、50，分配给假设区间的条件错误概率。噪声和区间扩展单独研究。
- test、write、harm 分别表示验证、回退和错误回退附加费，均以成功收益 1 为单位，默认 0.02、0.04、0.20。输出 expected_net 为建议动作的期望净收益，net_gain_of_testing 为最优检查相比立即停止的净增益。after_best_test 列出可能回执、概率、更新后的错误概率和下一步。若剩余动作不足或没有可区分的信息，检查字段为空。
- 这个工具对给定的实验分布求解，没有自动推断真实任务的错误率。若观测与已拟合的错误模式矛盾，程序拒绝继续计算，需复核版本与覆盖假设。

## 验证和复跑

从本目录执行。保留相邻 state_evidence、state_joint、state_branches 的只读数据和源代码。仅用 Python 标准库即可检查归档，作者环境为 macOS 上 Python 3.14。

```sh
python3 -B validate.py
python3 -B validate.py --full
shasum -a 256 -c SHA256SUMS
```

快速核对包括预算、观测、覆盖上界、同风险反例、初始解析值、控制器和模型分数。完整版对 432 个检查点各执行从 0 至 6 步的实际在线路径，每步按控制器指定的输入比较当时文件，终态独立验收。随后恢复原始文件并重做所有输入的成对行为测试、修复集合、决策表、噪声和模型回放。逐字节核对可能受数学库末位浮点差异影响。主策略与新错误模型均为实验工具，从不执行模型输出的代码。

若需在副本中重新生成数据，按 fixtures.py、study.py、sensitivity.py 的次序运行。默认写入 results，加 --check 只核对。worker.py 默认读取已存本地模型分数做回放。重新推理需要与[第二轮](../state_branches/README.md)相同的本地权重、词表、库版本与 Metal 环境。使用新的空输出目录即可保留现有记录。

```sh
HF_HUB_OFFLINE=1 /private/tmp/afc2/env/bin/python -B worker.py --model /private/tmp/afc2/qwen --out fresh
python3 -B worker.py --out fresh
```

临时模型文件不随实验分发，路径可替换。程序校验模型和分词器摘要，模型只负责从合法选项中选择，温度为 0.7。

## 数据与方法

- [trials.jsonl](results/trials.jsonl) 有 432 个文件快照的干预结果，含上轮 312 个和新增 120 个。jobs() 从上轮 C 状态重建变体并校验 id。6 个服务分别交叉 I、D。C 为未修改，R1–R6 为正确重构，B1–B6 为原有错误，N1–N5 为新区间错误。hits 是 122 个公开输入中产生差异的值。独立终验用 1、3、8、14、27、103。paths 包含八种修复集合的文件摘要及验收值。keep 同时要求功能正确与保留已审正确改动。
- [controller.py](controller.py) 将历史故障按全部输入的响应向量分组。不同服务中偶有同类错误产生不同响应的情况，故使用经验频数保留这些差异。候选输入对当前仍可能的所有模式具有相同响应时，只保留最小输入。无噪声情况下一个反例足以确认错误，多个通过不能视作相互独立。有噪声时对每类分别更新似然，允许重复观测。
- [primary.csv](results/primary.csv) 中 ready 只取 I、D 均正常且公式发生变动的旧组，即 72 个底层状态。overall 使用全部 312 个旧组检查点，未改、正确改写、错误改写分别给三分之一总权重。每个大类内各样例等权。总体预算不足以解决 I 和 D 就不干预，净收益为零。writes 含 I、D 和回退，只有回退额外计价。undo 是误回退占全部任务的比例。p_stop 是决定最终动作时、动手前的公式错误概率均值。brier 针对当时公式实际是否错误，包含先前就能确认的状态。net 按成功为 1 计价。oracle 免费知道错误真值，但修复仍占一步。
- [rollouts.jsonl](results/rollouts.jsonl) 为 16,128 条含权重的策略评价记录。method 中 no_test 立即停止，fixed 按第四轮既定输入顺序，independent 用每个输入的边际检出率做独立近似并按一步收益选择，greedy 用真实后验但只向前看一次检查，optimal 向前看全部剩余步骤。[frontier.csv](results/frontier.csv) 和 [trace.csv](results/trace.csv) 的 K 为保留、R 为回退、数字为所查输入。[prices.csv](results/prices.csv) 按价格复算初始决策。
- [prior_shift.csv](results/prior_shift.csv) 中 fitted 是假设先验，actual 是评价权重。[transfer.csv](results/transfer.csv) 中 known 用 B 组错误，shift 用 N 组，mix 按全部 11 种错误等权。均与正确重构等总权重。旧错误覆盖已知且在同分布下评价，不能据此估计未见项目表现。[heldout.csv](results/heldout.csv) 每次留出一类旧故障，评价仅含该类故障和正确重构各一半。[reserve.csv](results/reserve.csv) 更改条件错误的混合权重，属于事后分析。
- [noise.csv](results/noise.csv) 的 blind 忽略实际 5% 翻转，greedy 知道噪声但只考虑下一次检查，aware 按正确噪声做多步规划。计算精确遍历可能回执及其概率，未抽取随机样本。[noise_tree.csv](results/noise_tree.csv) 中 1 表示报警，0 表示通过。仿真只研究独立回执翻转。
- [worker.csv](results/worker.csv) 以旧组 ready 上的实际终态、模型合法动作条件概率求期望。values 为 1 时提供动作分数，menu 为 0 和 1 时分别正向及反向排列，mean 为等权平均。工具 K、R、T 分别为交付、恢复、验证。每次 T 使用控制器提供的最佳候选输入。[choices.jsonl](results/choices.jsonl) 通过 decision 关联 [policy.jsonl](results/policy.jsonl) 中的 212 份唯一输入及合法动作分数。单个模型的重复菜单、文件和历史不构成独立样本。
