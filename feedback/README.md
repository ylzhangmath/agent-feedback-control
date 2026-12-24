# 第三阶段 · 从单次干预走到闭环验证

[总体结论](总框架.md) · [控制框架](反馈控制框架-v1.0-rc1.md) · [终局与轨迹回放](终局对照.html) · [原型](loop.py) · [控制接口样例](control.examples.json)

**先复盘与冻结，再逐轮执行。** 第 24–27 轮[专项审计](时机专项审计.md)为 `3e52302`，[总方案](第三阶段方案.md)为 `6bd6bc9`。第 27 轮以已有独立复验收尾，不续作等待估计。第 28 轮起使用更适于配对替换与版本干预的受限工单环境。以下每轮报告都附逐点或逐题数据。

|轮|冻结提交|交付提交|检查入口|
|---|---|---|---|
|[28](r28/报告.md)|[805c2da](r28/PROTOCOL.md)|101e697|[九臂矩阵](r28/matrix.csv) · [共同合法集](r28/common.csv)|
|[29](r29/报告.md)|[c2dd61b](r29/PROTOCOL.md)|b14e3f6|[留出与删项](r29/performance.csv) · [参数](r29/frozen.json)|
|[30](r30/报告.md)|[acaa1a2](r30/PROTOCOL.md)|cfa187a|[闭环](r30/means.csv) · [策略差](r30/tests.csv)|
|[31](r31/报告.md)|[62036d5](r31/PROTOCOL.md)|92dc0c5|[迁移](r31/overview_tests.csv) · [最差域](r31/cross_tests.csv)|
|[32](r32/报告.md)|[f6f5819](r32/PROTOCOL.md)|54aa218|[消融](r32/tests.csv) · [实耗和等价包](r32/resources.csv)|

## 复算

保留仓库相邻目录。验证环境 Python 3.12.13、NumPy 2.5.5、Pydantic 2.14.4 及 Node.js。以下命令在 `feedback` 目录运行，沿用归档模型分数，在临时目录从原始任务重建，逐字节比对。不需要外网、模型权重或远程工具。不同压缩库或底层矩阵实现可能造成字节差异，先核对相应版本与逐行数值。请勿用 Python 的 `-O` 关闭断言。

```sh
set -e
export VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1
shasum -a 256 --quiet -c SHA256SUMS
python3 -B audit.py
python3 -B choose.py verify
python3 -B loop.py verify
python3 -B transfer.py verify
python3 -B system32.py verify
python3 -B checks.py
python3 -B wire.py
python3 -B panel.py
node check_panel.js
```

如需修改并重算，在独立副本中依序运行 `effect28.py`、`choose.py`、`loop.py`、`transfer.py`、`system32.py`，不加 verify 会写入结果。`wire.py --write` 与 `panel.py --write` 生成交换样例、模式和回放。使用不同模型、工单或价格必须另建版本并重做独立验证。

## 数据与证据边界

- [模型工单](models.py)按领域、字段类型、当前目标、计划值和消息模式组成 512 个相异键。局部提示相同才复用真实离线推理所得的五个字母分数。模型见目标和草案，没有整份历史。派工器处理板面、选取焦点和记录凭据。Qwen3-0.6B-4bit 与 SmolLM2-360M-Instruct-6bit 在本机 MLX 0.33.0、mlx-lm 0.32.2 上运行，权重和词表摘要随分数归档。额外核对两个本地配置均使用绑定输出嵌入。复采须在未含目标 JSON 的副本，按[模型版本表](../state_measurement/annotate.py)准备已校验的本地目录，再运行 `python3 -B models.py qwen 模型目录` 或将参数改为 `smol`。使用本地分数复算只复用神经推理，仍须实时更新执行状态、派工、采样并提交工具，不能由旧终局表推算新轨迹。
- [执行器](arena_fc.py)复用[版本与产物层](../state_versioned/workspace.py)及[增量度量](../state_framework/engine.py)。软件是数值规则和缺值策略，报告是统计口径与年份，排程是房间与时间，维护是发布与恢复版本。目标均含八项，依赖图分别为共用上游、报告公共输入、成对子项与串联。终验从最终字段导出材料与当期授权目标比对，再检查前置条款。验收逻辑不读取控制器的分数。复核器另解版本、重建板面并重算验收，复用同一材料规格。未使用真人或外部生产服务验收。
- [联合读出](choose.py)从原第 20–22 轮开发轨迹恢复参数。上一步预测仅作特征，完整域的趋势接口不代表已在干预后重新校准。不同系统可访问的结果仅限当时前缀。审计器为所有臂留存完整轨迹，不将纯研究日志写入成本当作在线必需成本。定价是资源权重，不是实测工时或账单。
- 第 28 轮 `branches.jsonl.gz` 中 base 为放行整条，其余以 k 起始后缀拼回。第 29 轮 `inputs.jsonl.gz` 的 y 与 `oof.csv` 中的真实结果仅供拟合或评分。第 30–32 轮 `traces.jsonl.gz` 每行是一条独立执行，包含 job、权限和缺测、策略参数、events。每步有工单、原提议、干预、实际执行、版本与验收。`control.scores` 是研究净差估计，`control.risk` 是同组特征的放行失败拟合，`trend` 和 `warning` 为前序读出。`runs.csv` 按执行汇总，`tests.csv` 以题为簇给前臂减后臂。`wins/hurt` 计终验翻转次数，`net_positive` 计题均净差为正的题数。费用包含额外采样，避免重复计价。
- [完整性检查](checks.py)验证第 28、30、31、32 轮 328 个任务的初始领域与目标组合均无重复，含日程的指纹也无重复。四域共享任务生成器和操作语言。每题与执行者只有一条分位带，区间不覆盖其他生成机制和任意模型的变异。第 29 轮有意复用第 28 轮，不能重复计题。
