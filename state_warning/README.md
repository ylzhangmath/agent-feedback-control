# 第二十二轮　真实执行中的提前预警与纠偏窗口

[预先固定的方案](PROTOCOL.md) · [完整报告](第二十二轮实验报告.md) · [逐步交互回放](预警与纠偏窗口.html) · [收敛判据](../trajectory_framework/收敛判据.md)

`b20e6b8` 在新题采集前固定三机制、事件、分工、分位和判据。执行模型为同一离线 Qwen3-0.6B-4bit，温度 .85，动态五选一。只用模型实际动作与模拟器回执重放。新执行原始结构沿用[十九轮](../state_prediction/README.md)，保留原仓库相邻目录。采集器 `source22.py` 指向独立目录，重采须在无新题数据的副本中指定本地模型，已有题会跳过。主评测不调用模型或网络。

## 复核

环境 Python 3.12.13、NumPy 2.5.5、Node 25.9.0。在本目录运行。

```sh
export VECLIB_MAXIMUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
shasum -a 256 --quiet -c SHA256SUMS
python3 -B verify22.py --replay
python3 -B browse.py --check
node check_browser.js
```

`verify22.py` 核对阈值后的实际报警、冷却和重复、目标时间、点误差、前缀截断。重算在临时目录逐字节比较，跨平台浮点或压缩版本可能改变末位。`warning.py` 直接运行会写 results。`cost22.py` 单独重测并覆盖时间表，受机器负载影响。`check_browser.js` 用模拟 DOM 验证展示数据，不做视觉比对。

## 表和方法

- [执行明细](results/executions.csv)与[检测](results/detect.csv)。choice_points 指下一步可用至少两个菜单项的点，options 另要求有明确可填补当前缺口的候选。menu 来自实际下一工作卡，绝不能作预警输入。A 由导出物重验，B 从生成产物测试，C 按所有版本重建要求再验收。持续时间与重复是操作性代理。检测和验收在部分字段上共享规则，零差异只支持实现一致。
- [全部预警](results/alerts.csv)。每行固定机制、事件、方法与触发分位。rule、simple、now、history、trend、joint 为规则、进度预算、当前、状态与历史、联合趋势读数、多指标联合。只有最末一种做 80/90/95 对照。no_ 前缀表示去掉一个分组重新训练，trend 的增量比较 history。AP 用同分并列的阶梯 PR 面积。缺分不进入概率损失，拒答进入覆盖与事件漏报。无报警的精确率、无事件的召回或无首次命中的窗口为空，不填零。
- [配对差](results/effects.csv)。正值为 joint 相对指定基线的增益，Brier 是基线减联合，AP 是联合减基线。Brier 差、精确率、事件召回、窗口比例按独立新题重抽 2,000 次，条件于预测器与阈值。样本过少和多重比较限制推断。未重新拟合校准算法。
- [事件](results/events.csv)、[已发信号](results/signals.csv)、[背景](results/context.csv)、[逐点分数](results/scores.jsonl.gz)。只对下一事件配对。target 或 due 为 0 表示未来六步未匹配。窗口为首次命中且提前至少两步、剩余至少两步、非已不可达、下一菜单有可用动作。alternate 还要求该动作与实际选择不同。背景可交叉，prep 按 M3 凭据，inspect 为检查操作，replan 为 D04 规则见证，full 为已全过后仍在执行。
- [运行时间和内存](timing.csv)。单线程逐点应用原状态更新、当前与历史摘要、联合分布、全部主报警器，逐个核对活动点打分。时长包括特征编码和读出，不含模拟器、模型、联网取证、持久日志和人工复验。空间为紧凑 JSON 在线状态及参数数组，未含 Python 对象开销。缓存与底层状态分开。
- 规则实现见 `observe.py`。计划读数用旧写或计划不符合，回退用已有成果且有失配或计划问题。严格提前量从事件起点减去首次命中步号。停滞需八步确认，故六步预测窗结构上无法证明起点前预警。预算越界、终局是端点，不能用近终点命中冒充长提前量。观察环境存在扰动时，下一菜单有动作不代表当下能保证恢复。
