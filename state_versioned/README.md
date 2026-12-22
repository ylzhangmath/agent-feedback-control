# 第十一轮　多版本、局部撤销与多人修改

[完整报告](第十一轮实验报告.html) · [可交互的记忆下界和协作轨迹](记忆下界与协作轨迹.html) · [协议](PROTOCOL.md) · [验证记录](VERIFICATION.md)

## 离线复核

从仓库的 `state_versioned` 目录运行。需要第九轮 `state_alignment/world.py` 的数据工具和第七轮 `state_trajectory/report.html5` 的页面样式。实测 Python 3.12.13、NumPy 2.5.5，页面构建另用 Pandoc 3.9.0.2，交互测试用 Node 25.9.0。冻结轨迹的复核不需要 GPU、外部账户或网络。

```sh
shasum -a 256 --quiet -c SHA256SUMS
python3 -B verify11.py
python3 -B -c 'from publish import verify_pages; verify_pages()'
node viewer_test.js
```

执行 `python3 -B replicate.py` 可在临时目录中从冻结模型决策生成所有派生实验表并逐字节比对。它对第九轮依赖创建临时目录链接，不改写本轮归档。模型计时、机器成本与页面不参加该比对。不同浮点库、Python 或 gzip 版本可能导致字节差异。若要在项目副本里覆盖结果并重新排版，可执行下列命令。

```sh
export VECLIB_MAXIMUM_THREADS=1
python3 -B automaton.py
python3 -B focus.py
python3 -B pairs.py
python3 -B evaluate.py
python3 -B verify11.py
python3 -B publish.py
node viewer_test.js
```

## 数据来源与复算入口

- [workspace.py](workspace.py) 产生需求、覆盖、计划批次、五选一工具菜单及产物。`data/live.jsonl` 是 48 条冻结的模型执行。`edit` 包含操作、版本号、赋值或撤销范围、是否生效。`peer` 是 B 的脚本写入。`offers` 为外部调度器的 A、B 两个候选，`winner` 为实际提交编号，−1 表示没有提交。`action` 为主模型 A 的工具选择。散列和输入长度、五个选择分数及选中下标均保留。产品由 `material` 给出，每条款四种模式的产品读数可区分。判定时间的当前产品来自已落地写入，不用本轮结束后的产品作为输入。
- 模型为第九轮相同的 [Qwen3-0.6B-4bit](https://huggingface.co/mlx-community/Qwen3-0.6B-4bit/tree/73e3e38d981303bc594367cd910ea6eb48349da8)。仅在需重采样且副本中没有 `data/live.jsonl` 时运行 `python3 -B workspace.py /path/to/qwen`。使用 Apple GPU、MLX 和第九轮本地加载器。每批最多八题，温度 0.85，未开启思考模式。版本、散列和依赖在 `data/model.json`。采集器跳过已有题号，计时只覆盖新增题。无需重采样即可检验已保存分数对应的选择和实际产品，未主张跨设备模型推理逐位不变。
- [automaton.py](automaton.py) 实现穷举和等价类细分。一个状态按顺序含目标、共享产品、最后作者、生效值位掩码、紧邻旧目标、原三态、每位作者待匹配的值。产品为空、作者未知或无待匹配均以 −1 表示。初始目标归一化到 0。`data/witnesses.jsonl` 中 a、b 是两段前缀，`event` 为共同下一事件。事件为二元组，第一项 −1 为生效目标，0 和 1 为 A、B，后一项为值。`ya` 与 `yb` 是这两个前缀要求的不同答案。
- `results/minimum.csv` 的 `states` 包括所有辅助状态，`classes` 为分布在所有截面的等价类总数，`now` 与 `recursive` 才是相同公开截面中最坏需要的单次和持续状态数。`results/scope.csv` 由 [focus.py](focus.py) 单独检验仅监测主执行者的范围。`results/collisions.csv` 中 `one` 和 `continuing` 大于 1 表示相同字段仍有多个可区分答案类。`C` 是各人最后一笔仍待重复的旧值，`set` 是生效集合。`data/codebook.jsonl` 索引每组公开目标与产品内部的紧凑编号。
- [monitor11.py](monitor11.py) 的 `Ledger` 保留每条款的生效版本赋值，`reference` 使用全前缀独立复核。`table` 由已枚举的编号生成确定性转移。四值双人实际执行先按本条款初始值作循环平移，再查表。`evaluate.py` 同时复核完整状态、实际压缩轨迹与前缀参考。对照检查的字典和个人原始写入供审计用，不计入最小编号。
- [pairs.py](pairs.py) 的 `settings` 和 `make` 重建八组配对。`data/pairs.csv.gz` 按主题和组合顺序保存 38,016 条，`m` 和 `n` 是模式与写入者数量。`partial` 为局部撤销位，`seen` 控制测试写入值是否曾经生效。`own` 与 `peer` 为相对模式，−1 为没有该笔写入，0 为现行值，1 为测试值。`invalid` 和 `fast` 调节旧计划与新路线。`win` 为生效编号。`data/examples.jsonl` 保存原始前缀与结果。`results/factorial.csv` 中 `H_min` 表示缺少个人和历史值记录时的最少强判错误，`both_min` 是额外公开最后作者及生效值集合时的下界。`credit_min` 判断 A 提案归属，`event_min` 判断事件级改案。
- `results/layers.csv` 测试多层指名撤销，错误数统计至少有一次失效判断错误的完整序列。`results/budget.csv` 固定最后一个未解决条款并比较一步或两步预算。`results/runs.csv` 按题汇总实际动作，`rounds.csv` 每轮一行，`board` 为 A 动作前的产品，`passed` 为其动作后的通过数，`changed` 仅含有效取值变化的条款。`keep1`、`keep2` 为保留初始值再加最近一或两层的账本。`whole` 将局部撤销错误地应用到整版。`A_credit` 为按提交编号核实的实际归属，`A_claim` 为仅凭内容猜测的归属，B 同理。
- `results/writes.csv` 每笔成功写入一行。`actor` 为 0 时代表真实模型，1 为脚本。`D0` 为第十轮团队读数，`team` 额外查历史，`local` 按人查重复错误，`prior` 只追认上一版，`owner_only` 要求最后产品作者就是本人，`broad` 在相关对象收到已获批编辑时重置全部关联记忆。`uncertain` 是只读 H、作者与生效值集合时的保守弃判标记。`D` 为主判据。
- `results/metrics.csv` 包含全体及按族指标，未定义的比率留空。`error`、`recall`、`precision`、`f1` 仅在判定子集计算，`recall_all` 包含弃判阳性。`lo/hi` 为判断错误率区间，`recall_lo/recall_hi` 为全阳性召回率区间。按题分族配对重抽 4,000 次。`results/cost.csv` 记录主机实测时间和序列化长度，未计入共享转移表、本地模型推理和外部服务成本。

## 复查一对同观测反例

```sh
python3 -B - <<'PY'
from workspace import DATA, loadlines
from verify11 import direct
r = next(x for x in loadlines(DATA/'witnesses.jsonl')
         if x['m']==4 and x['n']==2 and x['query']=='D' and x['fields']=='H3+author+set')
for key in ['a','b']:
    print(r[key], r['event'], direct(r[key]+[r['event']],2)[2])
PY
```

两段前缀的当前目标、产品、最后作者、H 和生效取值集合均相同，面对同一个写入却要给不同答案。可以在 `results/scope.csv` 中对照仅监测 A 与分别监测两人的状态数。
