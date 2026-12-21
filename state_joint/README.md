# 状态删减与控制成本实验

先看[第三轮实验报告](第三轮实验报告.md)与[方案及追加分析标识](PROTOCOL.md)。本目录以相邻的 [state_branches](../state_branches/README.md) 为只读依赖。所有配对基于文件与共享准备历史的摘要。无需远程服务或 API 密钥。

## 核对

在本目录运行。前两行仅使用 Python 标准库，原环境为 macOS 上的 Python 3.14。第三行核对存档。

```sh
python3 -B trials.py
python3 -B validate.py
shasum -a 256 -c SHA256SUMS
```

第一行从冻结文件逐条重做工具操作，使用已存模型分数展开概率树，并逐字节比较路径。第二行核对第二轮文件摘要、读数和动作预算、策略实际结果、读数隔离、干预后的条件概率、计费、理论特例和全部派生表。计时数据只校验完整性，环境改变会影响速度。使用不同数学库可能造成小数末位的字节差异。

## 重跑新推理

复用第二轮的模型文件及运行库，见其 [环境锁定文件](../state_branches/inference-lock.txt)。要求相同权重、词表、推理库版本和 Metal 设备。传入本地模型路径与新的输出目录。程序校验文件摘要，不向模型开放 shell。模型从合法工具中选择，只运行预先白名单中的 Python 公式。在其他目录做新的测量可保留本次存档。

```sh
HF_HUB_OFFLINE=1 /private/tmp/afc2/env/bin/python -B trials.py --model /private/tmp/afc2/qwen --out fresh
python3 -B trials.py --out fresh
python3 -B -c "from pathlib import Path; import control,worker,probes; d=Path('fresh'); control.run(d); worker.run(d); probes.main(d,False,True)"
```

示例所列临时环境与权重不随结果长期存放。缺失时按第二轮说明在本地准备后替换路径。重跑保留第一、二步预算的历史分数，只新算三步预算的输入。无需 GPU 即可核对全部已存结果。单独执行 control.py、worker.py、probes.py 时使用 --check 可避免覆盖正式结果。probes.py 加 --benchmark 会重新写入本机计时。

## 数据和计算约定

- [snapshots.jsonl](results/snapshots.jsonl) 中 original 表示来自原 48 点，另加 24 点。新场景名 R 对应原 refactor。R 表示保留原公式且增加等价括号。approved 是这项已审重构的源码摘要，仅供外部验收。snapshot 里的历史预算 2 用于保留原始摘要，工作模型推理前用当前预算覆盖。
- [outcomes.jsonl](results/outcomes.jsonl) 每个快照包含八种实际修复结果，ok 表示功能合格，undo 表示撤销已审重构，keep 要求功能合格且没有撤销。公开诊断输入为 5，终验独立使用 1、3、8、14、27、103。无须把诊断作为写操作。第一步 T 的公开回执转为缺失、正常、字段错误、数值错误、两种错误等类别。不同次序的修复在该实验中写入独立对象。模型树逐一核对每个次序的终态。
- [values.csv](results/values.csv) 记录控制器直接选择修复集合的结果。suite 为 original、cross、keep，依次为原组功能、补齐组功能、补齐组保护重构。diagnosis=1 允许先做一次 T。mask 为交接时读数集合，减号代表空集，oracle 可以区分真实场景。策略键顺序与 mask 相同，1 表示报警。叶节点是要执行的修复，减号表示不修。动作 E 恢复旧版已测试源码，和读取 E 是两个独立决定。
- p 是比例，writes、tests、reads 是每个检查点的平均次数。price 是每次写入折合通过率百分点，net_pp 是按百分制通过率扣成本。默认先最大化净收益，再最少写入、诊断、读数。平局按程序列出的顺序。allow T 的最少写入解不一定最少调用工具。[minimal.csv](results/minimal.csv) 的 value+writes 要求同时匹配参考净收益和写入数，不限制额外诊断。mandatory 是所有满足条件集合的交集。竖线列出不同备选。[conflicts.csv](results/conflicts.csv) 只评价无诊断的动作响应。
- [adaptive.csv](results/adaptive.csv) 将 cap 限为每条路径最多读取的不同传感器数，按前一项读数决定下一项。允许诊断时先完成读取，再决定是否诊断。[prices.csv](results/prices.csv) 单独研究读数收费，平局先省读数、再省写入。固定策略 mask 列出同分同成本选择，policy 展示第一项。按需策略 mask 是一棵最优树用到的变量并集，不代表每次都读。
- [probes.csv](results/probes.csv) 中 V 是可选首步公开公式复验，V_free 以免费复验结果取代 E 读数，动作 E 仍是恢复，V 读数 1 表示失败。[prior.csv](results/prior.csv) 按错误与重构比例重加权。[timings.csv](results/timings.csv) 的 ns 是单组全部迭代耗时，operation 列为读取或复验。
- b1_m0 至 b3_m3 共六个 JSONL。m0 为原工具顺序，m3 在首步循环左移三位，后续 F 在首位。actions 包含真实顺序，F 表示交付。decisions 对应 [新增分数](results/policy.jsonl) 或第二轮 results 及其 order 子目录的 policy.jsonl。模型信息见 [model.json](results/model.json)。合法字母分数在温度 0.7 下归一化。单个分支的概率为各步概率连乘，强制首步后只用后续条件概率。
- [worker.csv](results/worker.csv) 中 mode 为 worker 时完全放手，pooled 是同一套任务上的首步选择上限，holdout 为留一服务评估。shift=mean 对两个菜单的结果等权平均。规则不能读取服务名或真实场景。按净收益、少写、少诊断、少模型调用顺序选首步，计算同分用 11 位小数。calls 和 tokens 只统计交接后实际需要的模型调用和输入。强制动作跳过一次调用。[worker_folds.csv](results/worker_folds.csv) 的星号表示放手。[worker_minimal.csv](results/worker_minimal.csv) 以同模式的 IED 为参照，留出结果可能高于参考值，不等于理论上可删除。
