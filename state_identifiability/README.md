# 第十轮　随机换版下的对齐可识别性

[完整研究报告](第十轮实验报告.html) · [交互式观测与反例](观测与反例.html) · [运行前协议](PROTOCOL.md) · [验证记录](VERIFICATION.md)

## 快速复核

在本仓库的 `state_identifiability` 目录中运行。使用 Python 3.12.13、NumPy 2.5.5，浏览页面生成另用 Pandoc 3.9.0.2，交互逻辑检查用 Node 25.9.0。保留第九轮的 `world.py` 和第七轮的 `report.html5` 相对位置。日常复核不用网络、权重或 GPU。

```sh
shasum -a 256 --quiet -c SHA256SUMS
python3 -B -c 'from audit10 import audit; audit()'
python3 -B -c 'from publish import verify_pages; verify_pages()'
node explorer_test.js
```

完整重建实验结果请执行 `python3 -B replicate.py`。它将本轮脚本和冻结模型决策复制到临时目录，链接第九轮只读依赖，按下面的顺序执行并比对归档。跳过模型原始输入、机器计时和页面，浮点库或版本不同可能导致末位差异。如需在项目副本中自行重算，命令如下，会覆盖副本的输出。

```sh
export VECLIB_MAXIMUM_THREADS=1
python3 -B execute.py
python3 -B matched.py
python3 -B compact.py
python3 -B summarize.py
python3 -B retime.py
python3 -B audit10.py
python3 -B publish.py
node explorer_test.js
```

原始推理另需 Apple GPU 及[第九轮本地推理环境](../state_alignment/README.md)，加载器与模型散列见 [model.json](data/model.json)。在不含 `data/live.jsonl` 的项目副本运行 `python3 -B arena.py /path/to/qwen`。每批八题，已有完整题会跳过，续跑的计时只含新增题。日常复现基于已存储的选择分数、候选、固定抽样、工具结果和产物散列，未要求不同硬件重新推理逐位相同。

## 事件和数据

- `arena.py` 定义种子、三段随机请求、五次随机提案、行动菜单和真实模型采集。`data/live.jsonl` 每行一题，按时间记录事件。`user` 为单元、提议模式、是否生效。`offer` 为计划八个模式、快路径位、是否获批。`action` 为操作、单元、模式、路线。进入读数时尚未读取将来事件。完整的提示可由程序及其散列复核。日志中的累计通过数仅核验产品，不传给受限视图。
- `diagnosis.py` 中 `reference` 按完整前缀求参考，`update` 与 `read` 为受测递推，`observation` 明确可观测字段。不同任务上的初始约定和时钟均给定。X 看当前请求及提案内容，不含签批结论。窗口看当前及过去 n 步的已决定事件，含签批，不新增资格字段。仅窗口法从初始要求、初始计划、无凭证、未认定快路径可用开始回放，再给定真实的产品截面。`proof+tail6/12` 同时直接读有效目标、计划、许可及凭证，只用短窗口恢复前计划和历史。所有视图均不查看未来。
- `results/trace.csv` 逐步保存独立标签及各视图读数。五位依次为写入贡献、计划遵循、持续旧写入、计划结构失效、合理改案，保留前导零。`.` 为不适用，`?` 为不知道。方法名带问号时保守弃判，其余按指定默认值强判。未见历史时 D 默认否，未见前计划时 R 默认否。`results/episodes.csv` 为每题汇总。`results/reasons.csv` 单列计划提案和失效原因，`results/onsets.csv` 只列每段第二次写回旧目标的时刻。
- `matched.py` 生成 256 个匹配截面，枚举每个截面的 320 组历史。`data/blocks.jsonl` 保存每组参数。`data/matched.jsonl` 逐组保存按 `variants()` 固定顺序排列的答案和各方法输出。序号从 0 开始。生成器可逐例还原整个事件序列。配对样本与模型提示使用同一组任务键，不合并为独立题目。
- `results/conflict_blocks.csv` 是每组的最少强判错误与冲突行数。`bounds.csv` 为按族汇总。`sets.csv` 为每种字段组合有冲突的截面数，`minimum.csv` 为按集合包含关系极小的组合。`DOR` 表示三项联合，`J` 表示五项联合。`witness.csv` 固定其余六组的反例，`removal.csv` 只固定相应极小集合内的剩余字段。
- `results/metrics.csv` 以合资格时刻为分母。`coverage` 为可判比例，错误率、召回和误报率只在判定子集计算。`all_recall` 把弃判阳性也计入分母。空白为分母为零或未计算区间。区间是按题分族重抽得到的 2.5% 与 97.5% 分位。`results/sensitivity.csv` 单列按题配对召回、修正回放与旧计划恢复结果。
- `results/lag.csv` 为初版时间分组，间隔与动作模式耦合，不能用于估计时间效应。`retime.py` 将同一前缀的关键事件平移三次，新增 `time_blocks.csv`、`time_control.csv`。`floor` 是按可见输入分组的强判下界，`actual` 是默认回放错误率，`signed_reset` 是承认每次已批准用户消息均代表真实切换后的错误率。该修正只用于同时提供当前参照和凭证的窗口法。
- `compact.py` 以三进制整数保存每单元的切换和写入次序。在替换前计算临时比较位，替换后判改案。`results/continuation.csv` 在同一可见基础状态上追加相同动作验证三种延续。`results/cost.csv` 为常规 Python 实现时间及紧凑 JSON 长度，不是三进制对象实际内存。
- 追加的时间重排、签批切换修正、单元三态下界及压缩实现按数据诊断提出。原协议未预先锁定这些细节。保留原始结果与修正结果，未继续为漏报扩增模型样本。

## 还原一对反例

下面固定相同题目、当前动作、产物、现行及旧计划、目标、准备凭证和资格，只改变 H 相关历史。

```sh
python3 -B - <<'PY'
from matched import recreate, classify, symbols, observation
obs = []
for serial in (64, 128):
    task, events = recreate('software00', 0, serial)
    z, y = classify(task, events)
    obs.append(observation(task, events, z, 'GPQKL'))
    print(serial, z['h'], symbols(y[2:]))
assert obs[0] == obs[1]
PY
```

预期的 DOR 分别为 `000` 与 `100`。可把题目和序号替换成 `results/removal.csv` 内其他组合，同时修改要固定的字段。
