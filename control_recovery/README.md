# 第二十六轮　干预后的剩余任务可完成性

[实验报告](第二十六轮实验报告.md) · [预先方案](PROTOCOL.md) · [离线交互回放](改完这一步还做得完吗.html) · [第 25 轮](../control_value/README.md)

## 复算

从仓库根目录进入本目录，保留相邻研究目录及档案路径。使用 Python 3.12、NumPy，交互页检查另需 Node。以下流程不加载 GPU，不访问网络。

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
shasum -a 256 --quiet -c SHA256SUMS
python3 -B check26.py --rebuild
python3 -B publish26.py
node check_view.js
shasum -a 256 --quiet -c SHA256SUMS
```

[分支执行器](branch26.py)复原 [R24 主干](../control_timing/data/trunk.jsonl)和[既有检查点](../control_value/roots25.py)，只使用历史完整提示的模型分数作为缓存。`python3 -B branch26.py` 检查所有新流。`python3 -B study26.py` 可在原地重建全部 CSV。若从权重重新生成分数，只在不含本轮 data 的副本中，使用与[模型清单](../control_timing/data/policy.json)一致的本机 MLX 环境，运行 `python3 -B branch26.py 模型本地目录`，随后运行统计和复核。浮点计算环境变化可能导致末位或临界采样结果不同。

## 证据与复核

- [新增模型分数](data/cards.jsonl)每行依次为完整提示摘要、五项 logits、输入 token 数。先读取 R24、R25 已有缓存。摘要匹配时复用，按本轮全新分位重新选择。种子由 r26-fresh、根名、0 起的流号和绝对已完成步号组成。首提议和菜单已知。同一流四臂共用未来分位，新提示根据独立演化的状态构建。
- [分支档案](data/branches.jsonl.gz)每行记录一条分支。actions 为 [原提议位置,执行位置] 序列，均从 0 编号。delay 从根起计步，立即为 0，未出手为 −1。need 和 slack 是实际出手前的量，未出手同为 −1。reads 是放行后额外检查次数。passed 为独立验收成功，limit 为耗尽失败，proved 为必败证明。后者不估计部分成果。
- [前缀投影](visible26.py)仅用历史动作回执、公开依赖和当前工作卡。历史 accepted 与 removed 均直接读取回执。合规写入只在当前卡片上解析。读出不访问未来菜单、潜在真值、未执行步骤的模型输入、验收、题号或随机分位。`prefix25.features` 重扫全部原始主干发现入口，在执行当前提议之前提取字段。
- [独立校验](check26.py)通过私有评价端按真实目标重新核验动作、前缀分位、首次机会、收支、必败与导出物，对照未干预臂的共同前缀。逐折改写留出标签后检查预测保持不变。临时目录重建所有 CSV，再逐字节比对。
- [补充离线界](offline26.py)不参与训练与策略选择。只用已经算过的分数，不追加模型查询。沿 C/I/W 使用第 25 轮求和。D 在 N≤3 后对原本会写对的概率质量继续监控，其余质量扣费后进入自主执行。其余时刻按原策略拿到后继。第一次缺卡时保留 [0,1] 的成功概率及可能剩余的最多一次替换费和检查费。用另一次逐层概率传播复核 D。这里的界只适用于固定模拟器与归档分布，不能解释为频率置信区间。

## 表索引

|表|用途|
|---|---|
|[执行清单](results/inventory.csv) · [前缀](results/prefix.csv)|根名斜线后为 t。now、rule、last 是可重叠入口。need、left 为本步前，n、m 为假定改对后的剩余工作与预算|
|[逐根结果](results/roots.csv) · [等待窗口](results/windows.csv)|各臂通过次数、平均净值、累计付费及检查。first_lost 代表放行首提议就失去机会，later_unserved 为其他未替换且失败，W 包括只看一步后放弃|
|[预测](results/predictions.csv) · [预测损失](results/scores.csv) · [预测增量](results/effects.csv) · [分层](results/by_group.csv)|fold 按题留出，kind 整域留出。unfinished 限 n>0。effects 为 b 的 Brier 减 a，正值有利于 a。predictions 中 C/I/W/D 为通过概率，后四列预测实付概率和额外观察次数|
|[零余量精算](results/last_path.csv) · [精算误差](results/last_check.csv)|对照仅有的正确路径和所有留出读出。missed、false 以 .03 为界，只在零松弛这个特例有决策含义|
|[策略](results/policies.csv) · [成对差](results/contrasts.csv) · [分组](results/policy_groups.csv) · [价格](results/prices.csv)|gain 是对 C 的净增量，contrasts 为 a 减 b。rescued、spoiled 依赖共同随机数的配对方式，按流计，better、worse 按题平均净值计。per72 零填 8 题且不计入口前监控|
|[收益分解](results/accounting.csv)|事后审计。K 为 N≤3 时立即、否则永不替换。逐对给出全过率变化、节省替换费、额外观察费及净差。read_break_even 为同一批样本保持替换价 .02 时可承受的单次追加观察费，仅对观察更多的一侧计算|
|[离线反事实界](results/offline.csv)|各臂净值和差值的下上界。timing 区分立即、等待类、继续足够、未知。positive 为至少一个积极选择可证优于继续超过 .01，exact 为各臂区间均在 1e−12 内闭合|

[交互页模板](view.in)通过[publish26.py](publish26.py)内联已生成的汇总和流级记录，无需联网。每个入口的选择、图表和配对行由[检查脚本](check_view.js)遍历。
