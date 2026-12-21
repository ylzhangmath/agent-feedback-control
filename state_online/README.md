# 在线更新 E 和鲁棒决策

从[第六轮实验报告](第六轮实验报告.md)开始读。[方案](PROTOCOL.md)标出了主试验和事后补充。使用 Python 3.12.13 和 NumPy 2.5.5，不需要网络、模型推理或 GPU。依赖旧实验的冻结快照和白名单计算函数，保留相邻目录 state_active、state_evidence、state_joint、state_branches。

## 核验和复跑

在本目录执行。下例沿用此次运行环境。若临时环境过期，可改用安装了 requirements.txt 中 NumPy 的 Python 3.12。

```sh
PY=/private/tmp/afc2/env/bin/python
"$PY" -B validate.py
"$PY" -B validate.py --full
"$PY" -B identification.py --check
shasum -a 256 -c SHA256SUMS
```

快速检查用独立的穷举评分验证优化器，检查时序、可见回执、软更新、校准统计与计费。全量检查重做文件、全部流和单条在线回放，并与归档逐字节比较。同回执反例单独核对。浮点末位或随机数实现变化可能影响跨环境字节比较。全量运行需要约一至两分钟。若要在副本中重新生成数据，去掉 --check 并依序执行 cases6.py、stream6.py、review.py、online.py、identification.py。默认会覆盖副本中的同名结果。

## 单个控制器的用法

```sh
"$PY" -B online.py --left 4
"$PY" -B online.py --left 4 --robust
```

以上命令只显示冷启动计划。实际学习须跨任务复用同一个 Online 实例。以下是与实验工具的接口约定。

```python
from online import Online

learner = Online(robust=False, decay=0.97)
for task in stream:
    decision = learner.step(task.remaining_steps, task.compare_to_valid_archive)
    accepted = task.deliver_and_grade(decision["action"])
    learner.resolve(decision, accepted)
```

stream 和 task 是待对接对象。compare_to_valid_archive 只接收一个输入，返回是否发现行为不符。step 根据真实回执提前停止，返回 tested、p、p_end 和 action。keep 表示保留，restore 表示恢复。resolve 是本轮二选一终验契约专用的更新入口，适合即时反馈。完整的延迟与未标注实验见 stream6.py。实际系统需在外部确认当前版本和目标与参考的对应关系，禁止把有多种失败原因的验收位直接用作公式标签。

## 实验结构

- [cases6.py](cases6.py) 复用第五轮 I、D 均正常且源码已改的 102 个点，构造另外 102 个错误版本。所有源码来自本地固定表达式。主组和盲区对照在 [cases.jsonl](results/cases.jsonl)，保留测试组在 [fresh.jsonl](results/fresh.jsonl)。八位响应从低位到高位分别对应 71、2、96、98、7、9、17、32。这八个值是有限的候选菜单，终验另取 1、3、8、14、27、103。R 为应保留改写，B 为旧错误，N 为区间，P 为模 3 和模 4，H 为菜单全漏，F 和 V 分别为模 5 和模 7。完整响应只用于环境和已知分布参照。学习器冷启动仅用 B 组历史频率。
- [engine.py](engine.py) 用一个概率加上条件错误响应分布表示 E。在确定性可信参考下，选 k 个输入按顺序检查，发现错误就复原，否则保留。若 C(S) 是错误条件下至少被集合 S 中一个输入发现的概率，S_j 是前 j 个输入，则期望净收益为 1−0.02k + p[−1+0.96 C(S_k)+0.02 Σ C(S_j)]，求和从 j=0 到 k−1。对每个固定集合，最优顺序最大化前缀覆盖和，按删除最后一个输入做子集动态规划。鲁棒策略的最坏替换把额外错误集中在所有检查均漏的响应，覆盖率乘 0.9，再对风险区间两个端点取较小值。另与直接保留、直接回退比较。相同分数依次偏好保留、回退、较少检查和较小菜单位掩码。结果只在这类确定性策略和假设的范围内最优。
- [stream6.py](stream6.py) 每种预算、方法、种子维护各自的历史统计。单次计划只读过去的学习状态。当前受测对象在计划决定后加入，付费选择每一项才揭示一位。终验反馈在当前任务之后入队，延迟 d 表示再经过 d 个任务后可用于下次预测。仅当上报时更新主策略。无标签附加策略 partial 用已查询回执做软计数，没有检查就不更新。所有审计对原始交付前快照进行，审计花费单列。
- 主流种子 62170 至 62201，新增流 75920 至 75951。按段各 128 项，所有策略共享每条流的对象和外生随机数。主流为 B 50%、N 50%、N 80%、P 80%、P 20%、B 50%。新增流为 B 50%、F 65%、V 65%、V 25%、F 85%、B 50%。百分数指错误发生概率，类内与服务等概率。基准 informed 只知道对应段的分布，不知道单个任务标签。它在该分布下优化期望净收益，单一实现序列的收益或通过率不一定高于所有方法。
- [online.py](online.py) 在临时目录中执行两个种子的逐任务决策与文件交付，对应 [live.jsonl](results/live.jsonl)。[trace.jsonl](results/trace.jsonl) 和 [trace_fresh.jsonl](results/trace_fresh.jsonl) 保存两条四步流的三种策略、已学至哪个下标、当前 p、条件分布摘要、检查及验收结果。t 从零开始，报告用从 1 开始的任务序号。完整分布可从初始先验与已知回执顺序重建。
- [identification.py](identification.py) 单独构造同一菜单回执下的 10% 和 90% 风险环境，验证缺少独立反馈时的不可辨识性。[结果](results/identification.csv)按 32 个新种子汇总。

## 如何查表

[comparisons.csv](results/comparisons.csv) 为各流中段四个迁移阶段的 240 项组合。[paired.csv](results/paired.csv) 按相同种子相减，分别与 frozen 和 online 比，正值表示该项数值更高，损失指标以低为好。p10、p90 是 32 条流的经验分位数，higher 是该策略数值严格更高的种子数。[adaptation.csv](results/adaptation.csv) 按切换对齐每段前 32 项和末 64 项。

scenario 取 primary、fresh 表示主试验和新增错误，blind 表示第 2 段起条件错误中 25% 为菜单盲区，delay16、delay64、quarter、no_labels 表示反馈限制，audit10、audit100 表示后台抽查，adaptive、fresh_adaptive 是追加的更新和复盘策略。每个结果子目录中，summary.csv 包含全流 full、四个迁移段 shift 和六段 s1 至 s6。blocks.csv 按 32 项切分，seeds.csv 按种子统计，calibration.csv 给停止时的十个等宽风险分箱和实际错误率。ECE 为分箱均值与实际频率绝对差的加权和。

| 方法名 | 决策或学习规则 |
|---|---|
| frozen / reserve | 冻结旧分布 / 冻结含额外覆盖的先验 |
| rate / online | 只学错误率 / 还学条件覆盖 |
| robust / explore / both | 联合学习加最坏情况优化 / 随机探索 / 两者均加 |
| informed | 知道分段真实分布的期望参照 |
| fast / slow | 历史折扣改为 0.85 或 0.995 |
| mix / mix_robust | 三时间尺度预测混合 / 再加鲁棒决策 |
| surprise | 低风险保留后失败才补查 |
| partial / partial_ex | 仅用已见局部回执更新 / 再加探索 |

success、undo、miss 分别是通过、误回退与漏检未修复占所有任务的比例。utility 为净收益，取成功 1 的口径，含审计费。tests 是决策中的检查数，audit_extra 是另外计价的后台步数。brier_start、brier_end 分别对应任务开始和付费观测后、交付动作前的原始错误概率。overconfident_miss 为实际漏检且预测低于 5% 的任务比例。没有把随机种子、菜单、重复快照或路径数作为独立仓库样本。
