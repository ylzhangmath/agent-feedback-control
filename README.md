# Agent Feedback Control · 长程智能体反馈控制

**已完成三阶段 32 轮受控研究。** [总体框架 v1.0 RC1](feedback/总框架.md) · [反馈控制框架 v1.0 RC1](feedback/反馈控制框架-v1.0-rc1.md) · [同题终局对照](feedback/终局对照.html) · [复核与数据](feedback/README.md)

**开放式任务设计草案**　[最小可行反馈闭环](open_control/README.md) · [从影子观测到现场验证的研究路线](open_control/验证路线.md)。拟优先验证交付前能否发现有证据、可纠正的缺口。

**系统设计评审 v1.0**　[独立判断与 MVP v0.2 候选方案](design_review/README.md) · [32 轮研究证据矩阵](design_review/01-研究证据矩阵.md) · [真实 Agent 接入能力](design_review/03-挂载与平台.md) · [第 33 轮只读观测草案](design_review/10-第33轮草案.md)。

**第 33 轮 A2　离线复核**　[研究报告](shadow33/phase_a2/README.md) · [事件契约与 32 轮映射](shadow33/phase_a2/EVENTS.md) · [逐题首报](shadow33/phase_a2/results/tasks.csv)。用交付和取证双时钟、状态循环及资源窗口重放 265 点。14 题出现复核候选，4 题在下一次工具操作中自行补齐并交付。现有证据不足以支持自动终止，暂未进入 B。

**第 33 轮 A　静默观测**　[研究报告](shadow33/phase_a/README.md) · [轨迹回放](shadow33/phase_a/轨迹回放.html) · [逐题计量](shadow33/phase_a/results/tasks.csv)。dsh 与 DeepSeek Flash 实跑 24 道新编开发题，20 题曾全过，19 题最终全过，17 题完整交付。4 题触发停滞复核，全部属于多表分析。每题仅一次自然执行，尚未评价干预收益或跨模型迁移。

**第 33 轮前置核验**　[自主 Agent 四组结果](shadow33/autonomy/README.md) · [修订方案](shadow33/autonomy/PLAN.md) · [得分与资源](shadow33/autonomy/pilot/scores.csv) · [前期接入](shadow33/README.md) · [正式观测准入表](shadow33/READINESS.md)。暂停受限菜单实验，改用 dsh 与 DeepSeek Flash 自主生成命令。两道开发题四组均交付 1/2，未见动态更新的额外交付。一个分支缺账，独立来源与任务复杂度仍不足。暂缓正式入组。

第 32 轮在 96 道新题上分别运行两个本地模型。192 次执行中，原始 Agent 通过 25 次，末段简单修复 92 次，完整候选系统 87 次，等额增配自主工具 85 次。完整系统相对原始 Agent 有增益，对简单规则和增配工具均缺少胜出证据。结论限于可机械验收的受控任务。

智能体在一项任务中连续执行了几十步。期间需求变了，同事改了文件，工具回执又迟到了。**只看当时能拿到的证据，怎样判断哪些成果仍然有效，下一步该继续、复核，还是改计划？**

本仓库用可回放的任务、模型执行轨迹和公开日志研究这个问题。第一阶段的成果是 **[任务状态度量框架 v2.0 RC1](state_framework/状态度量框架-v2.0-rc1.md)**，用于记录当前状态、变化来源和证据缺口。能否用这些记录预测后续进展，以及干预能否提高最终交付率，需要分别检验。

[联合验证报告](state_framework/第十八轮实验报告.md) · [46 项指标字典](state_framework/指标字典-v2.0-rc1.csv) · [状态样例](state_framework/state.examples.json) · [复核指南](state_framework/README.md) · [预测研究路线](state_framework/第二阶段路线图.md)

第二阶段成果为 **[趋势预测与提前预警框架 v1.0 RC1](trajectory_framework/README.md)**。[第十九轮](state_prediction/第十九轮实验报告.md)比较状态和历史的增量价值。[第二十轮](state_calibration/第二十轮实验报告.md)将进展、保持、回退、预算内达标和终局成功放进同一份概率分布。联合预测通过了预设的一致性检查，但在部分任务的首个检查点仍明显高估成功率。[交互报告](state_calibration/第二十轮实验报告.html) · [数据与复算](state_calibration/README.md)

[第二十一轮](state_decision/第二十一轮实验报告.md)把概率放回实际决策时刻检验。改变检查点权重改善了两类公开环境的早期预测，但相同概率档内的具体任务仍可能出现方向相反的偏差。[对照校准误差与 Unknown 覆盖](state_decision/第二十一轮实验报告.html) · [数据与复算](state_decision/README.md)

[第二十二轮](state_warning/第二十二轮实验报告.md)新增 104 条受控执行。协作任务的 98 次回退报警中有 97 次命中，但 333 个回退事件中只有 4 个在首次命中时同时具备时间和直接补缺选项。[回放预警与纠偏窗口](state_warning/预警与纠偏窗口.html) · [第二十三轮迁移审计](state_transfer/第二十三轮实验报告.md) · [第二阶段收尾](trajectory_framework/阶段审计.md)

第三阶段开始验证实际干预收益。[第二十四轮](control_timing/第二十四轮实验报告.md)在 72 个静态任务上比较一次替换。预测和余量规则各有 14 题通过，逐题结果相同。按预设价格，预测的平均净收益低 .00179，证据不足以推荐替代规则。[同点回放与价格敏感性](control_timing/同点干预与终局收益.html) · [数据与复算](control_timing/README.md) · [原路线图](trajectory_framework/第三阶段路线图.md)

[第二十五轮](control_value/第二十五轮实验报告.md)从同一批主干恢复 160 个检查点，比较继续、立即和等一步。50 个放行就会失败的零松弛点里，只有 3 个值得立即替换。在 64 个首次信号上，完整状态未能比进度预算更可靠地预测干预净收益。[逐点查看三种选择](control_value/同点干预价值与可识别性.html) · [数据与复算](control_value/README.md)

[第二十六轮](control_recovery/第二十六轮实验报告.md)在同一批 160 个检查点上执行 10,240 条新分支。必要工作缺口与余量改善了接管后完成率预测。首次信号上，按缺口选择时机比全部立即干预少替换 923 次、少通过 1 次，净收益优势来自节省费用。[逐点回放与成本分解](control_recovery/改完这一步还做得完吗.html) · [数据与复算](control_recovery/README.md)

[第二十七轮](control_wait/第二十七轮实验报告.md)用 72 道独立新题复验等待的价值。在 65 道首信号仍差至少 4 项的任务中，等待比放弃多通过 2 次，比立即干预少通过 2 次。两项净收益差均未通过预设检验。末窗保护多替换 250 次，只多救回 1 次。[等待费用与最后窗口](control_wait/等待成本与最后纠偏窗口.html) · [数据与复算](control_wait/README.md)

[第二十八轮](feedback/r28/报告.md)比较 9 种动作，[第二十九轮](feedback/r29/报告.md)按整题留出评估动作选择。[第三十轮](feedback/r30/报告.md)使控制器在干预后的新轨迹中持续重估，[第三十一轮](feedback/r31/报告.md)更换模型、依赖、预算、权限和可见性。[第三十二轮](feedback/r32/报告.md)在独立题上比较六套架构、组件删项和普通资源替代。[时机专项审计](feedback/时机专项审计.md) · [预设收敛判据](feedback/第三阶段方案.md)

## 两次都是 8/8，中间发生了什么？

在协作任务 `C/software00` 的第 31 步，操作前后都通过了全部八项验收。展开[原始事件记录](state_versioned/data/live.jsonl)，就能看到这一步修复了什么。

| 时点 | 通过项数 | 发生的变化 |
| --- | ---: | --- |
| 第 30 步结束 | 8/8 | 第 6 号条款要求的值是 `1`，当前值符合要求 |
| 撤销此前的一次需求变更 | 7/8 | 第 6 号条款恢复为要求 `3`，原来的值不再合格 |
| 协作者写入 `0` | 7/8 | 该条款仍未通过 |
| 智能体写入 `3` | 8/8 | 该条款重新通过 |

第十八轮回放了 **208 条受控执行轨迹**，共 **11,143 个检查点**。其中 74 条轨迹里有 **198 步**发生过增减，前后通过的项目却完全相同。只保存完成率会漏掉这些变化。[汇总数据](state_framework/results/state_counts.csv) · [逐条执行统计](state_framework/results/per_run.csv)

**亲手回放**　克隆仓库后，用浏览器打开本地的[交互报告](state_framework/状态度量框架-v2.0-rc1.html)，点击「回放同一检查点」。选择 `C · software00`，将滑块调到第 31 步。在「完整有序」和「混合缺失」之间切换。两种视图都能确认 8/8，但缺了一份事件正文时，系统只能把变化来源标为未定。

## 系统记录哪些信息？

[状态更新器](state_framework/engine.py) 按事件顺序处理目标变更、协作者操作和智能体动作。每个检查点只使用截至观察时刻已收到的信息，后来的验收结果留给离线核对。

| 核心记录 | 要回答的问题 |
| --- | --- |
| M1 · 验收成果 | 哪些项目仍然通过，哪些已失败，还有哪些无法确定？ |
| M2 · 变化来源 | 哪些增减来自需求变更、协作者或智能体自己？ |
| M5 · 计划适用性 | 当前计划还能满足有效目标和许可要求吗？ |
| M6 · 硬约束 | 这次操作实际走的路径是否获准？ |
| E · 证据 | 每个判断依据哪一版记录，缺什么信息？ |
| B · 剩余资源 | 还剩多少步、时间或费用？本轮试点只核算步数。 |

接入时，先看 [JSON 样例](state_framework/state.examples.json)，再用 [JSON Schema](state_framework/state.schema.json) 检查结构，用 [Python 校验器](state_framework/portable.py) 检查字段之间的约束。每个字段都标明证据状态，区分确定、部分确定、未知、冲突和不适用。例如，计划获批不能证明实际操作走了获准的路径。

## 按问题查实验

| 研究问题 | 分轮报告 |
| --- | --- |
| 同样的状态，换一个预算还该选同一个动作吗？ | [01 最小充分状态](state_pilot/首轮研究报告.md) · [02 同点分支](state_branches/第二轮实验报告.md) · [03 控制成本](state_joint/第三轮实验报告.md) |
| 旧证据何时失效，何时值得再查一次？ | [04 证据版本](state_evidence/第四轮实验报告.md) · [05 主动验证](state_active/第五轮实验报告.md) · [06 在线校准](state_online/第六轮实验报告.md) |
| 有了当前状态，还需要多少历史？ | [07 十步预测](state_trajectory/第七轮实验报告.md) · [08 观测与历史预算](state_observability/第八轮实验报告.md) |
| 按计划行动，为什么还会偏离目标？ | [09 目标与计划](state_alignment/第九轮实验报告.md) · [10 需求换版](state_identifiability/第十轮实验报告.md) · [11 多人协作与撤销](state_versioned/第十一轮实验报告.md) |
| 证据不全时，什么时候可以行动？ | [12 缺失与延迟](state_observation/第十二轮实验报告.md) · [13 诊断与控制](state_control/第十三轮实验报告.md) |
| 如何区分交付、准备和没有可见进展的探索？ | [14 候选指标验证](state_measurement/第十四轮实验报告.md) · [15 义务拆解](state_semantics/第十五轮实验报告.md) · [16 交付与知识变化](state_dual/第十六轮实验报告.md) · [17 准备价值](state_relevance/第十七轮实验报告.md) |
| 哪些信息必须保留，删掉后会漏掉什么？ | [18 联合验证与删项实验](state_framework/第十八轮实验报告.md) · [前十七轮证据索引](state_framework/前十七轮证据索引.csv) |
| 状态能增加多少预测信息，概率能否用于具体决策时刻？ | [19 状态与历史的预测价值](state_prediction/第十九轮实验报告.md) · [20 联合趋势预测与概率校准](state_calibration/第二十轮实验报告.md) |
| 在固定步号、固定余额和变化触发时，哪些概率值得参考？ | [21 条件校准与 Unknown](state_decision/第二十一轮实验报告.md) |
| 风险能否提前识别，换环境后还能用吗？ | [22 提前预警与纠偏窗口](state_warning/第二十二轮实验报告.md) · [23 跨任务泛化与失效边界](state_transfer/第二十三轮实验报告.md) |
| 只有一次干预机会，预测能否比规则选得更好？ | [24 同点干预与终局净收益](control_timing/第二十四轮实验报告.md) |
| 同一时刻出手、等一步或继续，哪一种更值得？ | [25 干预价值的预测与识别](control_value/第二十五轮实验报告.md) |
| 改完当前动作，剩余任务还能按时完成吗？ | [26 干预后的剩余任务可完成性](control_recovery/第二十六轮实验报告.md) |
| 继续监控值得吗，何时会永久失去纠偏机会？ | [27 干预机会的未来价值](control_wait/第二十七轮实验报告.md) |

**结果的适用范围**　上述 198 步来自验收规则明确、可以回放的受控任务。开放软件日志往往只有工具返回码和最终结果，无法据此确定每一步代码是否正确。[第十三轮的干预实验](state_control/第十三轮实验报告.md)也显示，即时修复带来的优势在六步后缩小，终局样本尚不足以确认成功率提高。

## 复核第十八轮

**先核对开头的 198 步。** 从仓库根目录运行以下命令，只需 Python 3 标准库。程序逐步比较操作前后的通过集合，再检查中间是否记录了新增或丢失。

```sh
python3 - <<'PY'
import gzip, json

with gzip.open("state_framework/data/closed.jsonl.gz", "rt") as log:
    hits = [
        (row["part"], row["rid"])
        for row in map(json.loads, log)
        if row["prior"] == row["M1"] and any(ids for pair in row["M2"] for ids in pair)
    ]
print(len(set(hits)), "条轨迹，", len(hits), "步")
PY
```

**再做完整复核。** 保留相邻的实验目录，从仓库根目录运行以下命令，检查状态恢复、缺失观测、接口样例、报告和文件校验和。需要 `uv` 和 Pandoc，首次准备 Python 环境可能需要联网。重放本身无需模型权重、GPU 或 API 密钥。

```sh
cd state_framework
uv run --python 3.12.13 --with pydantic==2.14.4 --with numpy==2.5.5 python -B verify.py --full
```

成功时输出包含 `Verified 208 resumes, 11143 steps`。若已安装 Node.js，可在同一目录运行 `node check_panel.js`，检查 46 项指标和 272 个回放视图。

完整复核会逐字节比较压缩文件和生成的 HTML。归档使用 Pandoc 3.9.0.2，Python 和 zlib 版本也可能影响结果。其他轮次的环境、数据来源和运行方式见各自目录中的 `README.md`。
