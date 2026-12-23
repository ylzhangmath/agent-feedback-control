# 状态度量框架 v2.0 RC1　研究交付

[交互总览](状态度量框架-v2.0-rc1.html) · [规范](状态度量框架-v2.0-rc1.md) · [第十八轮实验](第十八轮实验报告.md) · [逐项字典](指标字典-v2.0-rc1.csv) · [前十七轮索引](前十七轮证据索引.csv) · [第二阶段提案](第二阶段路线图.md)

第十七轮在 `1322bbc` 归档后复核，[专项收尾](M3_CLOSE.md)及[运行前方案](PROTOCOL.md)提交于 `826d245`。第十八轮回放代码和原始结果为 `cedd027`。不执行日志中的命令，不需要网络、模型推理或线上用户数据。保留同仓库相邻目录。第二阶段没有启动。

## 复核

本目录内，使用 Python 3.12.13、Pydantic 2.14.4，归档环境含 NumPy 2.5.5，报告生成用 Pandoc 3.9.0.2，交互逻辑测试用 Node 25.9.0。保持断言开启。

```sh
shasum -a 256 --quiet -c SHA256SUMS
python3 -B verify.py --full
node check_panel.js
```

校验在临时目录从前轮档案重放，比较结果表、压缩流和结构化接口，测试 208 次恢复、遮挡边界、无效输入、字典、通用接口、HTML 与校验和。Node 用模拟 DOM 检查所有可选项和时间位置，不验证浏览器排版。运行时间仅检查记录结构与方案门槛，不要求跨机器耗时相等。压缩文件逐字节比对依赖相容的 Python 和 zlib。

## 研究路径

- `runs.py` 对接[第十四轮工作区适配器](../state_measurement/frames.py)、[第十轮工作区](../state_identifiability/arena.py)与[第十二轮事件](../state_observation/feed.py)。A、B、C 分别来自[第七轮](../state_trajectory/executions.jsonl)、[第十轮](../state_identifiability/data/live.jsonl)、[第十一轮](../state_versioned/data/live.jsonl)。B 和 C 的同名任务须用组别区分。
- `engine.py` 只收初始化合同和有序事件。`joint.py` 对照产物参照、核对[第九轮卡片](../state_alignment/data/cases.jsonl)、分层和删项。`missing.py` 在同一批检查点遮挡，汇总两个实验，事件头、锚点和有限值域沿用第十二轮。`external.py` 读取[公开环境与软件提取档案](../state_trajectory/data/)及[第十七轮表](../state_relevance/results/positive.csv)，只在过程计算完毕后接终局。
- `data/closed.jsonl.gz` 主键为 part、rid、k。含完整日志得到的读数与比较辅助列，不能直接用作缺失条件下的输入。`data/visibility.jsonl.gz` 为 C 的五种通道，键增加 profile。answer 是可见回答，known 的顺序为 M1、M2、M3、M4、M5、M6、D03、D04、D15。M2 压平为三对增失。yes、maybe 对应必过交集与可能并集。skip_wrong 是事后核对列。revision 只标识该步收到旧正文。
- `results/` 包括状态、覆盖、通道、删项、卡片、环境、软件、终局与试点接口。`contract.py` 为固定结构的前缀读数，`portable.py` 为跨任务交换结构。[通用 Schema](state.schema.json) 需配合 Python 语义校验。[通用样例](state.examples.json)不带终局标签。
- `catalog.py` 将[原始方法](../state_metrics/v1/候选指标池.csv)和 `decisions.tsv` 按 ID 连接。增量成本高、中、低沿用原粗分级，新 D15 按组件核对成本估计。未实测的费用不作定量外推。`publish.py` 嵌入字典、三个案例和报告，离线可交互，源表链接依赖仓库目录。

## 重新生成

优先使用只读复核。确需重新生成时，依次运行 `joint.py`、`missing.py`、`external.py`、`contract.py`、`portable.py`、`catalog.py`、`publish.py`。可单独使用 `bench.py` 更新 `cost/`，它会覆盖原机计时，建议在独立副本执行，随后字典、报告和校验清单需同步检查。所有统计均以归档执行为对象。未新采集开放任务中途验收、人工复标和生产费用。
