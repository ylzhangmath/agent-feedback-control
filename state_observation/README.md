# 第十二轮　不完整事件下的状态估计与主动观测

[完整报告](第十二轮实验报告.html) · [任选检查点与补查路径](观测决策与轨迹.html) · [运行前协议](PROTOCOL.md) · [验证记录](VERIFICATION.md)

离线阅读可直接打开任一 HTML。回放页带有 48 条执行、36 个切点、0 / 1 / 3 轮等待和 0 至 5 单位预算。先选择起始条件，再点回执或快照。深绿色按钮给出推荐查询，展开页内对照可以查看参考答案。页面使用真实冻结回执展示每一步，不能用它改写掉线原因或模型动作。

## 复算

从仓库的 `state_observation` 目录运行。依赖第十一轮的 [冻结记录](../state_versioned/data/live.jsonl)、[工作区](../state_versioned/workspace.py)、[前缀参考程序](../state_versioned/monitor11.py)及它们导入的仓库模块。上一轮 [模型元数据](../state_versioned/data/model.json) 记录了模型版本与采集条件。第九轮 [world.py](../state_alignment/world.py) 提供任务族名和确定性数据工具，第七轮 [HTML 模板](../state_trajectory/report.html5) 用于报告排版。

实测 Python 3.12.13、NumPy 2.5.5。页面构建另用 Pandoc 3.9.0.2，交互逻辑检查使用 Node 25.9.0。复算无需模型推理、外部服务或网络。

```sh
shasum -a 256 --quiet -c SHA256SUMS
python3 -B check12.py
python3 -B replicate.py
python3 -B -c 'from publish import verify_pages; verify_pages()'
node viewer_test.js
```

`replicate.py` 在系统临时目录复制脚本，链接仓库内旧轮依赖，从第十一轮的冻结执行开始，重新生成并逐字节比对 26 个 CSV 或 JSONL 文件。仅排除机器计时和页面。不同运行环境的浮点输出可能有差异。要在项目副本中重建全部结果和页面，按下列次序运行，会覆盖同名产物。

```sh
export VECLIB_MAXIMUM_THREADS=1
python3 -B experiment.py
python3 -B blind.py
python3 -B check12.py
python3 -B summarize.py
python3 -B supplement.py
python3 -B audit.py
python3 -B publish.py
node viewer_test.js
```

## 主要入口

- [feed.py](feed.py) 定义可见输入与可信起点、六种故障、回放和对照。原始记录只读。源轮次从 1 起，族、条款、模式和提案编号从 0 起。
- [policy.py](policy.py) 的 `Knowledge` 接受可见输入，枚举候选并计算查询分组。`Solver` 求最小最坏费用、等权平均费用、受限预算和最优固定组合。`Archive` 属于评测侧，只提供被选的原始查询答复。穷举支持以有限取值和独立补全为前提。
- [experiment.py](experiment.py) 生成同点对照，混合组另比较预算、等待、价格与同步。 [blind.py](blind.py) 独立构造无声缺失和绑定丢失的反例。
- [summarize.py](summarize.py) 聚合指标和按任务重抽的区间。 [supplement.py](supplement.py) 做事后信息源消融、提前停止等待、故障种子复查。[audit.py](audit.py) 导出所有最优首查，核对快照反例和补充分析。[check12.py](check12.py) 对照第十一轮独立标签和小规模穷举解。
- [publish.py](publish.py) 从 [报告源稿](第十二轮实验报告.md) 和 [回放模板](viewer.in) 构建两页。页面预先算好每次任意合法选择后的实际返回分支。推荐查询会在所有可能的返回值上求解，显示的数据只走冻结记录的实际路径。[viewer_test.js](viewer_test.js) 检查操作逻辑。

## 数据字典

`key,k` 唯一标识原始执行点。通道为 `profile`，混合故障为 `mixed`。答案顺序是 D、O、R。`0` 为否，`1` 为是，`?` 是 Unknown，`.` 不适用。回执名取类型加轮次。U 为需求决议，P 为计划提交，A 和 B 为两位执行者。G 为有效目标，L 为当前计划，W 为 A 行动前的产物与准备凭证。`all` 为整段缺口。查询路径用斜线连接。

| 文件 | 读法 |
|---|---|
| [trace](results/trace.csv) | 每种通道的逐点参考、直接判断、回调强判和源序强判。`unseen` 为缺口数，`worlds` 为相容历史数，`labels` 为联合答案种数。`pD/pO/pR` 仅作等权参考。`lost/late` 是当前段内仍未收到的事后分类，`new_lost/new_delay` 只计本轮新增。控制器不可见这些真值 |
| [profiles](results/profiles.csv) · [axis](results/axis.csv) · [uncertainty](results/uncertainty.csv) | 通道与任务族汇总、逐项覆盖和未决子集概率诊断。`missed_positive` 为 Unknown 中的真实阳性，`fn` 只计强判为 0 的阳性 |
| [payments](results/payments.csv) · [costs](results/costs.csv) | `worst` 保证判全的最小上界，`static` 最小固定组合，`uniform_opt` 等权期望下界。`*_spent` 取实际回答的付费总数 |
| [budget_paths](results/budget_paths.csv) · [frontier](results/frontier.csv) | `robust` 指存在可保证策略，适用于所有同点行，不能理解成廉价策略也有保证。`best_uniform_coverage` 是限额最优值。`budget` 策略全程使用等权限额决策，回放页则在余款足够时优先切回最小最坏树 |
| [axis_paths](results/axis_paths.csv) · [choices](results/choices.csv) | 各单项独立付费，以及联合未决点的首查最优集合。`alternatives` 是先选某项且以后最优时的最坏总价 |
| [deadline](results/deadline.csv) · [wait_paths](results/wait_paths.csv) | 冻结切点等待后再查。`after` 是付费之前的诊断，`unresolved` 是缺口数量。`young` 仅指起初有年龄小于三的缺口 |
| [early](results/early.csv) · [early_paths](results/early_paths.csv) | 提前停止等待。`cap` 为允许等待上限，`ticks` 为实际等待，`critical` 为停止时能单独改变诊断的缺失字段 |
| [tariffs](results/tariffs.csv) · [anchors](results/anchors.csv) · [sensitivity](results/sensitivity.csv) | 不同价格和同步间距。`refresh` 不含首个起点。间距比较另用固定十二轮分段的同一条故障流 |
| [ablations](results/ablations.csv) · [ablation_paths](results/ablation_paths.csv) | 信息源上限。`unsafe` 表示有某种返回结果仍然未决。`after` 使用实际返回结果 |
| [blind](results/blind.csv) · [blind_pairs](results/blind_pairs.csv) | 两类可见信息相同的历史对。计数单位为构造对，涉及点数单独去重 |
| [paired](results/paired.csv) · [transport_seeds](results/transport_seeds.csv) · [timing](results/timing.csv) | 整题配对百分位区间、故障种子 0 到 8、单机耗时（微秒）。主种子为 0，重抽种子为 121144 |

[相容前缀](data/witnesses.jsonl)、[无声缺失与解绑](data/blind_examples.jsonl)、[相同快照](data/snapshot_pairs.jsonl) 均保留成对见证。JSON 中的 `null` 表示不适用。重建起点使用对应任务最近一个六轮段之前的全部记录。
