# 第二十七轮　把干预机会留到以后值多少钱？

[实验报告](第二十七轮实验报告.md) · [冻结方案](PROTOCOL.md) · [交互查看费用和最后窗口](等待成本与最后纠偏窗口.html) · [前一轮](../control_recovery/README.md)

## 复算与审计

在完整仓库的本目录运行，保留其他轮次的静态工作区、监控器、冻结训练数据和[模型清单](../control_timing/data/policy.json)。数据复算仅需 Python 3.12、NumPy，交互页自动检查使用 Node。归档分数可离线复核，无需重新推理。

```sh
export VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1
shasum -a 256 --quiet -c SHA256SUMS
python3 -B test27.py
python3 -B verify27.py
python3 -B publish27.py
node check_view.js
shasum -a 256 --quiet -c SHA256SUMS
```

`python3 -B score27.py` 可原地重建结果表。只有重新采集模型分数才需要 MLX 和本地权重。用本轮不含 data 的独立副本，按顺序给 `run27.py`、`fork27.py`、`last27.py` 各传同一模型目录，再运行统计与复核。分词器、权重、合法 token、系统提示、库和设备类型受清单约束。模型计算的浮点末位可能因硬件环境改变，因此档案回放与重新推理分别对待。

## 执行顺序

1. [run27.py](run27.py) 比较新题的键和完整任务内容摘要。历史生成编号为 0–23、100–107、200–211、300–305、400–407、500–523。每个编号按三种工作区各计一个独立题目。对新的 700–723 号从空工作区执行至完成、预算耗尽或越界。[主干](data/trunk.jsonl.gz)按题存完整步骤，每步为提示摘要、提议位置、实际动作描述、回执、执行后快照摘要。位置从 0 编号。
2. [fork27.py](fork27.py) 逐步读取公开回执，沿用第 24 轮 observer 复原首信号，另取首次中等缺口入口。控制只用当前提议和可见信息。每个根每流四个分支，流 0 为自然主干 choose 分位，其他三流用 r27-more。相同任务不同入口的同一流按绝对步配对，不当成独立重复。首个提议固定，分叉后各自取得实际工作卡。[分支](data/branches.jsonl.gz)中 moves 为原提议和最终执行位置的二元序列。took 记出手前的已完成步号 t、N、s 和是否最后窗口。expired 记首次越界前的 t、N、s 和提议类型，可以在替换后出现。
3. [last27.py](last27.py) 只在评价端分析自然主干上所有首次越界动作。自改对该动作后沿连续正确路径补齐条件分数。对可达分支用[第 25 轮概率求和器](../control_value/bounds25.py)计算成功概率界。未查询质量只进入上界。额外查询与实际任务耗费分离。此时决策分支和实际付费均已固定。
4. [score27.py](score27.py) 先在每道题内平均，再对题配对重抽。仅用实付费用。G 和 K 只组合已执行的同点分支。价格敏感性维持行为不变，不训练新模型。
5. [verify27.py](verify27.py) 对照自然随机流、旧版触发器、实际菜单与独立验收。校验器通过复制环境试走原提议核实是否会越界，此信息只用于复核。检查每条分支在替换前与放行分支相同，直接从动作记录再计算收费与策略差。前向概率传播独立复核末窗界，临时目录重建全部表后逐字节比对。[test27.py](test27.py) 包含六项确定性单元测试，使用历史模板构造边界，不进入样本。
6. [publish27.py](publish27.py) 从表格生成自包含的交互报告。[页面测试](check_view.js)在 Node 中检查各入口、费用组合、样本切换和末窗数值，对照净值与成对差。

每个阶段的 [main](data/main.jsonl)、[future](data/future.jsonl)、[final](data/final.jsonl) 逐行保存新增完整提示摘要、五项 logits 和输入 token 数。后一个阶段可以读取前一阶段相同提示的分数，决策阶段不能读取后补的离线末窗分数。所有提示均由仓库内的模拟任务生成，无外部项目操作。

## 数据字典

- [执行量](results/volume.csv)、[推理量](results/compute.csv)、[题目清单](results/tasks.csv) 区分自然任务、独立检查点、配对分支和唯一提示。queries 为定位首信号所需的前缀查询数。
- [逐点结果](results/roots.csv)中 root 斜线后为 t，下一个提议的动作序号为 t+1。now 是首次可执行信号，middle 是首次还差 4 至 6 项的可执行点，cross 表示原提议使完工不再可行。pass 为各臂通过次数，DC、DI 为同点平均净差。
- [每流记录](results/streams.csv)、[等待窗口](results/windows.csv)中 paid 是实际出手，self 是未付费自行通过，lost_now 与 lost_later 是未出手即在本步或后续永久越界。C_cross_t 为越界前最后可纠正时刻，C_loss_at 为越界动作序号，C_until 从入口至该最后时刻间隔几步。H_guard 只标记保护规则额外替换的分支。I_pass_missed 比较立即分支，H_pass_missed 比较末窗保护，二者可能重叠。
- [策略结果](results/policies.csv)、[配对差](results/contrasts.csv)、[分组](results/groups.csv)和[价格重算](results/prices.csv)中 large 为首信号 N>3，now 为全部首信号，middle 为中等缺口入口，all72 为全部任务。两个字母按前者减后者。区间用题级重抽。rescued_tasks 为至少一组流从失败变成功的题数，按题的非零救回比例另给 Clopper–Pearson 区间，只提示稀疏性。positive 按题平均净差计数。wins、losses 依赖配对分位的选择。read_even 与 fee_even 是单独改变该种费用令平均净差为零的代数解，方向取决于哪个策略消费更多，负解没有正价格下的交点。未发生差异费用时留空。
- [自然末窗](results/boundary.csv)逐题给出首次越界提议、替换动作、连续正确路径质量、总概率界和净收益界。act 指超过最低净增益要求，skip 表示放弃至多损失 .01，unknown 表示计算界不足。不能混同四流重复的经验成功率或统计区间。
