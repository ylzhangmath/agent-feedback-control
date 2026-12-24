# 第二十五轮　干预价值与可识别性

[冻结方案](PROTOCOL.md) · [研究报告](第二十五轮实验报告.md) · [主要数值与区间](第二十五轮结果表.md) · [离线交互对照](同点干预价值与可识别性.html) · [第二十四轮归档](../control_timing/README.md)

## 怎样复算

保留其余轮次的相对目录。本目录在 Python 3.12.13、NumPy 2.5.5 上验证，交互页另用 Node 检查。复算无需 GPU 或网络。

```sh
export VECLIB_MAXIMUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
shasum -a 256 --quiet -c SHA256SUMS
python3 -B verify25.py --rebuild
node check_value.js
```

`analysis25.py` 在原地重建结果，`publish25.py` 从结果表单独生成 HTML。数值库或处理器改变可能造成浮点末位差异。对照结果时区分入口、执行任务、重复流和实际模型提示数。

### 只在空数据副本中重采

保留相邻的 [R24 模型清单](../control_timing/data/policy.json)、主干和分叉。相同本机 MLX 环境，用 `python3 -B sample25.py 本地模型目录` 运行续行，再用 `python3 -B bounds25.py 本地模型目录` 做有限补算。断点恢复只读已记录的卡片分数。权重、分词器、模型修订、系统指令、温度、候选词表与 R24 相同。不同批次下的模型浮点值不一定逐位相同，因此用归档分数重放检验执行。这里所有模型调用都只涉及合成工作区。

## 证据分流

1. `roots25.py` 从[既有主干](../control_timing/data/trunk.jsonl)恢复 t 步后的场景，保留第 t+1 步已经提出、尚未执行的动作。`prefix25.py` 独立地按原状态更新器和风险阈值逐步发现入口。全部入口必须与 R24 档案严格一致。预测侧不能读取评估器后续卡片、分支终点、任务 ID、题号或未来提议。用模型五项分数的比较另有去除分数对照。
2. `sample25.py` 在每个根分别做 12 次三臂实验。各臂共用由根、重复序号和绝对步号决定的随机分位。分支真实状态各自演化。只复用完整提示摘要完全相同的分数。后续 token 的采样不受工作区编号以外的其他题影响。`data/sample.jsonl` 只存 R24 缺少的新提示分数和长度，完整重复流记在 `data/rollouts.jsonl.gz`。每步记录原提议位置和最终执行位置，从 0 开始。只有首步或等待后的第二步允许不同。读出终点、余额、未完成组件和快照摘要。
3. `bounds25.py` 将真实模型条件分布分配给可行后继，重合状态共享子树。相同任务内状态键包括时间、全部值、笔记、当前焦点和最近三步动作回执。工作卡、菜单、转移、验收都由这些量确定。任一未求值前沿的未知成功质量至多为其到达概率。缺卡不当失败，已超必要写入界才记必败。先完成零松弛唯一成功路径，再对其他未决点每轮最多问一张影响质量最大的卡，最多 12 轮。`data/bounds.jsonl` 不参加重复流采样和模型读出。前沿质量可因不同动作使用同一张卡而相加。它是计算优先级，不能当成某一事件概率。
4. `predict25.py` 采用六折按题留出和三折整工作区留出。固定岭系数，训练目标来自新流配对差。每道训练题总权重相同，供试题的所有时间点与所有重复共同留出。`analysis25.py` 对三种入口分别出表。额外列出落在相同粗状态的不同任务对，以及把留出策略代入既有计算界的描述性审计，不作为新的通过条件。
5. `verify25.py` 单独按回执与依赖图核查失败证明、每一步提议与替换费、完整终点。对全部根另做正向概率质量传播，检查后向求和。每折把留出标签改成异常大的常数，核对留出预测是否保持不变。复建结果表逐字节核验。

## 读表

|表|含义|
|---|---|
|[清单](results/inventory.csv) · [前缀](results/prefix.csv)|root 的斜线后为已执行 t。now、rule、last 是可重叠入口。slack=剩余主动作−必要写入。progress 为里程碑通过比例|
|[重复估计](results/estimates.csv) · [分半噪声](results/noise.csv)|C 放行，I 立即，W 等一步。IC 是 I 减 C，其他以此类推。first、second 分别用六条流。self_gain 同批挑选与评价，split_gain 换半评价，均限离线|
|[计算界](results/bounds.csv) · [补算清单](results/queries.csv)|lo、hi 为固定模型下的净收益界。exact 为无需未查询质量。wait_fee 不含额外观测。U 未知，C 表示继续至多损失 .01|
|[识别分层](results/identification.csv) · [重合与反例](results/collisions.csv) · [配对](results/pairs.csv)|positive 至少一种积极动作可证优于继续 .01 以上，part 还不能选定时机。不同工作区和入口内样本不足仅作描述。distinct 合并重复题内的不同点，不作独立推断|
|[预测](results/oof.csv) · [误差](results/loss.csv) · [配对增量](results/effects.csv)|fold 按任务，kind 按工作区。cross 为两半残差乘积，有限样本可能为负。a/b 的增量为 b 的误差减去 a，正值有利于 a。各策略用完全相同的留出点|
|[策略](results/policies.csv) · [与基线比较](results/versus.csv) · [分层](results/groups.csv) · [价格](results/prices.csv)|动作未知回退到继续后仍进入全体。gain 相对继续，versus 为 full 减 other。题级区间未重训。per72 把未触发任务的增量设为零，未计前缀监控费|
|[策略计算界](results/policy_bounds.csv)|把留出动作直接套入计算界。gain 为净增，regret 为相对最佳可用动作的机会损失界。dominated 为可证落后超过 .01 的点，within 为可证最多落后 .01 的点。机会损失只计局部动作，不重复扣读出费|

## 适用限制

这是对静态模拟器和固定模型续行的受控分支计算。重复 12 次不能替代独立新任务。通过已知依赖关系证明的失败只针对全部通过的二元终验。概率界对给定的固定卡片分数成立，未估计换模型、改目标或未知协作影响。实验价格、阈值和模型结构均为研究假设。
