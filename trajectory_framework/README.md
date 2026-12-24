# 第二阶段交付　趋势预测与提前预警 v1.0 RC1

**第二阶段在第 23 轮结束。** 先看[六项判据与两个出口](阶段审计.md)，再读[框架正文](趋势预测与提前预警框架-v1.0-rc1.md)和[状态指标复审](状态指标复审.md)。[下一阶段路线图](第三阶段路线图.md)为待确认提案。

|研究环节|入口|
|---|---|
|第 19–21 轮为何收尾|[状态与历史增量、联合结构、概率和拒答](专项收尾.md)|
|事前停止线|[收敛判据](收敛判据.md) · [22 协议](../state_warning/PROTOCOL.md) · [23 协议](../state_transfer/PROTOCOL.md) · [执行细则](../state_transfer/METHOD.md)|
|预警是否足够早|[报告](../state_warning/第二十二轮实验报告.md) · [回放](../state_warning/预警与纠偏窗口.html) · [复算](../state_warning/README.md)|
|能否跨环境复用|[报告](../state_transfer/第二十三轮实验报告.md) · [最差域和区间](../state_transfer/第二十三轮结果表.md) · [复算](../state_transfer/README.md)|
|接口|[严格结构](forecast.schema.json) · [语义检查](contract.py) · [来自实际预警的样例](forecast.example.json)|

## 调用约定

同一份状态可以对应不同的调用窗口。以运行、步号、观测截止、状态版本、模型与策略定位一次输出。基于[第一阶段接口](../state_framework/state.schema.json)的状态引用应能回查验收、来源和缺口。新事件或修订后失效，不能覆盖旧时刻的观测历史。

`Forecast` 是有限预算任务的传输格式。发行方先对照[联合事件顺序](../state_calibration/events.py)传入 `marginals(mass,allowed)`，应用固定范围和逐事件审查，最后才创建可见记录。测试例中的 `unknown` 值永远为空。`reference` 仅允许同类群体参照。`na` 为不适用。`in_scope` 指当前场景至少有一类可用读出，不保证每个预测可用。样例只订阅预算风险，未列风险不等于安全。超过切点的分数为相对风险，窗口仅反映当前可见条件。禁止向在线接口追加未来事件时间、评价者可见的动作选项和终局结果。

## 复核

本目录以 Python 3.12.13、NumPy 2.5.5、Pydantic 2.14.4 验证。保留仓库相邻数据目录。先按各轮说明复算，再执行以下命令。无推理服务、网络抓取、干预或新校准。

```sh
shasum -a 256 --quiet -c SHA256SUMS
python3 -B audit.py
python3 -B verify.py
```

`audit.py` 从分组计数核算条件偏差、核对主预警窗口、逐域检查增量和迁移标准，只按原始动作重放检查点并检查复制隔离。`verify.py` 对照 27 个联合基向量、支持掩码、真实分数与阈值、非法字段、超额概率、拒答及截断预算。结构和校验程序用于研究，不提供生产环境安全背书。
