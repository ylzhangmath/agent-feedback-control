# 版本化行为证据实验

先读[第四轮实验报告](第四轮实验报告.md)与[实验设计和事后项目](PROTOCOL.md)。建议保留相邻目录 [state_joint](../state_joint/README.md) 和 [state_branches](../state_branches/README.md)，第四轮以它们为只读依赖。

## 复现

在本目录执行。核对与回放只需 Python 标准库，无需网络、模型权重或 GPU。

```sh
python3 -B validate.py
python3 -B validate.py --full
shasum -a 256 -c SHA256SUMS
```

快速版检查历史文件完整性、版本失效、动作预算、已存策略、工具概率树及主要表格。完整版还在隔离临时目录重新执行干预、差分检查、独立验收、工作模型路径、回执漂移、等价改写和目标换版对照，逐字节核对输出。原回放环境为 macOS 上的 Python 3.14。其他数学库可能导致少数浮点数末位差异。

新推理使用第二轮相同本地环境、权重、词表、模型元数据和 Metal 设备。环境准备方法见[第二轮说明](../state_branches/README.md)。可使用以下命令将新的模型分数和动作树存到独立目录。临时模型文件不随实验长期分发，路径可按本地位置调整。

```sh
HF_HUB_OFFLINE=1 /private/tmp/afc2/env/bin/python -B agent.py --model /private/tmp/afc2/qwen --out fresh
python3 -B agent.py --out fresh
python3 -B - <<'PY'
from pathlib import Path
import lab4, decide, worker4, robust, targeted, goal
d = Path("fresh")
lab4.run(d, False)
decide.run(d, False)
worker4.execute(d, False)
worker4.run(d, False)
robust.run(d, False)
targeted.run(d, False)
goal.run(d, False)
PY
```

单独调用除 agent.py 外的实验脚本时，默认写入 results。核对已有数据请加 --check 或用上面的 validate.py。agent.py 不传模型时只重建和核对已存工具树。

## 样本和权重

- 六服务共用第二轮 18 次工具调用的准备历史。legacy 是第三轮 72 个原检查点。expanded 含 264 个，stress 含 312 个。每个服务有配置两种、依赖两种、不同源码版本若干。每一组都包含前组，不相加。全部场景为自建软件任务。
- C 是未改动，R1 至 R6 是正确且受保护的等价编辑，B1 至 B6 是原错误、低值、高值、余数、区间、保留压力错误。legacy 每类一个版本，expanded 每类五个改动版本，stress 每类六个改动版本。未修改、正确改动、错误改动按三类等权。每个服务、I 和 D 组合等权。suite 函数对 C 重复赋权，不增加样本数。
- 原来的 576 个修复集合全部匹配第三轮文件摘要和验收。主实验 312 × 8 共 2,496 组修复，另跑 312 × 25 共 7,800 条不同有序工具路径。等价改写额外 120 个变体和 48 个目标条件独立列出。所有路径来自共享文件、服务与模型输入，不用它们估计独立样本显著性。
- 公开输入列表在 lab4.py 的 PANELS，末组从 32 起每次加 5，最大 107。独立终验用 1、3、8、14、27、103。主实验不使用这些输入来探测。样例与故障在设计时共同构造，检出率只描述这个分布。等价改写另外用 1 至 128 全域核对行为一致性，该核对结果不作为控制器观察。

## 查找数据

- [snapshots.jsonl](results/snapshots.jsonl) 保存交接文件、共同历史及摘要。snapshot.budget 继承原始归档，只用于保持历史标识，执行时按本轮预算决定可用动作。protected 仅供终验使用。
- [outcomes.jsonl](results/outcomes.jsonl) 的 probes 记录源文件版本与实际比较过的输入、新值、归档值。paths 的键是不同修复集合，减号表示不修。动作 I 同步配置，E 恢复已测公式，D 安装必需依赖。ok 是功能验收，keep 额外保护正确重构，undo 标记错误回退，wrong 列出公式没通过的独立验收输入。实验源码只执行固定白名单中的表达式，模型不能写代码。
- [values.csv](results/values.csv) 中 wins 是通过比例，oracle 是完整场景上界，gap_pp 是差值百分点。writes、spent、inputs、calls 分别是平均修复数、复验所占步骤、检查输入对数、复验调用数。mode 包括完整场景 oracle、旧读数 old、已有回执 cache、仅保留结果 binary、整批一步 batch、每四个输入一步 blocks。cap 是最大公开样例数。缓存和完整场景仅计交接后的开销。策略仅用状态类别，不直接用摘要、代码、服务名或场景身份。斜线分隔策略键，顺序与 mask 一致。子策略的 pass/1 指通过且花费一步。目标是先最大通过率，再少写入、少检查步数、少输入、少调用。
- [conflicts.csv](results/conflicts.csv) 对固定修复集合检验响应一致性和共同最优动作。decision_mass 是有最优动作冲突的读数组覆盖的全部任务权重，与平均损失不同。[ablation.csv](results/ablation.csv) 是免费匹配回执条件下的八种删减。[detection.csv](results/detection.csv) 只在源码发生改动时估计漏检和通过后的错误比例。
- [policy.jsonl](results/policy.jsonl) 与 [model.json](results/model.json) 保存 1,152 份不同模型输入的合法分数和元数据。[trees.jsonl](results/trees.jsonl) 保存 576 个起始状态，包括服务、I、E、D、剩余修复动作上限和菜单。最多三项不同修复，F 可提前交付，超过三步的多余修复额度不再展示。模型只见当前状态类别，不见具体样例数。菜单 0 使用服务顺序后接 F，菜单 1 全部反向。修复成功后更新状态，菜单排除已做动作。温度 0.7 下在合法工具内归一化。[ordered.jsonl](results/ordered.jsonl) 提供各次序实际终态。
- [worker.csv](results/worker.csv) 中 keep 是按动作路径概率加权的期望交付率，menu=mean 对两套界面等权。calls 为模型调用数，tests 为复验次数。受限模型的每项工具选择都计入剩余动作数。所有掩码都复用同一组模型分数。与第三轮相比提示、目标和工具选择不同，只在本轮内做对照。[guard.csv](results/guard.csv) 中 keep 只约束回退，rule_pass 统一分配全部修复。[reactions.csv](results/reactions.csv) 是 I、D 正常时的回退概率。
- [drift.jsonl](results/drift.jsonl) 与 [drift.csv](results/drift.csv) 是回执过期的配对结果与频率加权。仅取发生过改动的检查点，edit_rate 为之后再次改变的比例。[bank.jsonl](results/bank.jsonl) 保存每份产物在 122 个公开输入中不同于归档的值。若有 m 个差异，抽 k 个不放回的漏检概率为 C(122−m,k)/C(122,k)，由此得到 [random_panels.csv](results/random_panels.csv)。
- [selected.jsonl](results/selected.jsonl) 与 [targeted.csv](results/targeted.csv) 是选点探索。显式分支条件只在白名单源码上求值，不读取完整业务结果。无条件时选输入 5。check_cost 取 0、1、2，表示已有回执、现场整批一步、选点加执行两步。[rewrites.jsonl](results/rewrites.jsonl) 按 parent 关联旧快照，替换 calc.py 即可恢复新变体。
- [goal_pairs.jsonl](results/goal_pairs.jsonl) 中 parent 相同的两条记录只更换目标。新旧目标的公开样例和独立参考函数分别编写。模型未参与该项分析。[goals.csv](results/goals.csv) 比较同一预算下以历史归档或现行目标作为依据的决策。
