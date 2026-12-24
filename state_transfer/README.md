# 第二十三轮　固定趋势与预警的迁移审计

[协议](PROTOCOL.md)与[执行细则](METHOD.md)依次在 b20e6b8、86bf2fa 固定。[研究报告](第二十三轮实验报告.md)和[数值表](第二十三轮结果表.md)给出结论。保留相邻目录，沿用[公开归档](../state_trajectory/第七轮实验报告.md)和[新题](../state_warning/README.md)。仅重放、拟合和评价，无下载、模型推理或干预。

在此目录，Python 3.12.13 和 NumPy 2.5.5，复算到临时目录。

```sh
export VECLIB_MAXIMUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
shasum -a 256 --quiet -c SHA256SUMS
python3 -B verify23.py --rebuild
```

`run.py` 原地生成 results 和硬件依赖的 timing.csv。`tables23.py` 重建速查表。`path_audit.py` 复算额外的测试内路径去重敏感性。机器耗时不作逐字节复算，浮点末位可能随平台改变。

- [清单](results/manifest.csv)按执行记录域、键、任务、合并模板、模型、模式、角色、长度、完整路径摘要及排除原因。角色 0 为开发，1 为常规测试，2 为整族执行者留出。路径摘要与总长度只用于查重或计分。测试折可由 `records.Matrix` 的模板 SHA256 顺序和[拟合表](results/fits.csv)重建。拟合表列训练题数、目标域训练量、两类支持、测试族与触发阈值。少样本模型按域平衡训练损失，阈值仍用实际训练点的未加权分位。
- [风险表](results/risk.csv)逐目标列出可计分覆盖、可计分子集基率、Brier 和 AP。[事件表](results/alerts.csv)去重计事件，误报分母为所有测试主动作。[切片](results/slices.csv)给出同折重训下的时段、预算、动作和任务族。分层仅作诊断。空格表示不可计算，不能当零。
- [配对差](results/effects.csv)的 a/b 为损失 b 减损失 a，正值有利于 a。domain-history/simple 等为指定模式内的同点差。[簇总量](results/clusters.csv)可直接按簇重复抽样。固定随机种 202623，2,000 次有放回等概率抽簇，每次汇总损失差除以汇总点数。条件于现有训练集和折分，未估计重训变动。支持不足只看描述。多项次分析不作为独立确证。
- [通道结果](results/transport.csv)中 full 为完整历史反事实读出，served 和 same_simple 均只在历史可证的相同点，base_route 全体按 simple 或 time，fallback 有可证历史则优先使用。二者仅是离线损失，不能据此解除线上 Unknown。[软件终点](results/software.csv)按仓库单列。
- 复核覆盖第 22 轮事件总量、阳性点、验收集合、前缀截断、组间隔离、拒答、全部配对差与纯乱序等价检查。[路径敏感性](path_sensitivity.csv)在每公开环境、每角色内按完整编码仅保留 SHA 排序首条，重新拟合。属于重复权重审计，未改变锁定判据。
