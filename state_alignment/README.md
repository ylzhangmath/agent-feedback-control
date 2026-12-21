# 第九轮　目标对齐与计划对齐

打开[完整报告](第九轮实验报告.html)、[形式化定义和指标字典](形式化定义与指标字典.html)、[逐步查看 48 条模型执行](执行轨迹.html)。HTML 可离线使用，文献链接和外部数据来源需要网络。[运行前协议](PROTOCOL.md)在提交 `5d12b3f`。Markdown 版本为同名源文件。

## 从冻结选择和事件离线复核

[验证记录](VERIFICATION.md)列出隔离重算的范围与实测结果。

在仓库的 `state_alignment` 目录执行，保留第七轮的相对目录。实测 Python 3.12.13、NumPy 2.5.5、Pandoc 3.9.0.2、Node 25.9.0。下面的 python3 应指向装有 NumPy 的解释器。无需模型、网络、用户日志或额外账户。

```sh
shasum -a 256 --quiet -c SHA256SUMS
python3 -B validate.py
python3 -B -c 'from checks import audit; audit()'
python3 -B -c 'from publish import verify; verify()'
node viewer_test.js
```

## 重新计算

推荐执行 `python3 -B replicate.py`。它在临时目录生成实验输出并与本轮归档逐字节比对，不改写归档。可附加固定软件日志路径一并复核。该检查跳过冻结的输入与机器计时，不跨浮点库版本保证字节一致。

如需保留原始计时和散列，请在仓库副本内重算。`memory9.py` 覆盖机器计时，浮点库和渲染版本也可能造成字节差异。

```sh
export VECLIB_MAXIMUM_THREADS=1
python3 -B cases.py
python3 -B measure.py
python3 -B validate.py
python3 -B memory9.py
python3 -B forecast.py
python3 -B reuse.py
python3 -B checks.py
python3 -B unique9.py
python3 -B publish.py
node viewer_test.js
```

`reuse.py` 无参数时核验第七轮工作板和四个公开环境，保留已冻结的 `results/software.csv`。要复算软件审计，按[第一轮说明](../state_pilot/README.md)取得[固定软件数据版本](https://huggingface.co/datasets/tarsur385/swe-verified-gemini3-flash-trajectories/tree/b5515d1dce40036633293b70477f0633b24593f7)，执行 `python3 -B reuse.py /path/to/data.jsonl`。读取前强制核对 SHA-256，仅读取结构及工具回执，没有执行日志命令。公开衍生材料的署名和许可参照[第七轮来源](../state_trajectory/README.md)。本轮不收录原对话、源代码补丁和模型权重。

## 原始推理可选

运行过的本地权重为 [mlx-community/Qwen3-0.6B-4bit](https://huggingface.co/mlx-community/Qwen3-0.6B-4bit/tree/73e3e38d981303bc594367cd910ea6eb48349da8)，由[第二轮的本地加载器](../state_branches/policy.py)校验。环境见 [agent_meta.json](data/agent_meta.json)。本轮使用 Apple GPU、批量不超过 8、关闭思考模板、仅读取候选字母分数。完全重采样请使用项目副本，将该副本原有 `data/agent.jsonl` 移到另一个备份位置后执行。采集器默认跳过已有题号，评审会覆盖冻结分数，不宜在主副本试跑。

```sh
python3 -B inference.py collect /path/to/qwen
python3 -B inference.py judge /path/to/qwen
```

重新推理后从 `measure.py` 开始重算。硬件和批次改变可能影响模型分数，因此主要复现单位是冻结的分数、动作和产品。`validate.py` 检查每一步的提示散列、候选、固定种子采样、回执、产品散列与独立验收。不能从选择分数反推出权重，也未声称跨设备复现原位浮点值。

## 文件和口径

- `world.py` 定义四个工作区、动作菜单和参考验收。`cases.py` 单独生成配对事件、终点向量与评审问题。`monitor.py` 仅消费前缀，`measure.py` 最后对照标签。`stats9.py` 负责阈值、排序、任务聚类和区间。`memory9.py` 重放所有前缀，执行记忆替换和遮蔽。`forecast.py` 先提取特征，再以单独函数读取未来标签。`checks.py` 做后续压力测试与结构校验。
- `data/cases.jsonl` 中 `case` 为 1 至 12，按报告顺序。`pos` 为命名现象是否发生，合理重规划和有益探索也有正例。`truth` 按 GPCV 排列，须按字符串读取，以免表格软件吞掉前导零。`quadrants.jsonl` 为交叉对照。对应分数在 `scores.jsonl` 和 `quadrant_scores.jsonl`。
- `data/questions.jsonl` 的 `text` 是模型实际看到的卡片内容。系统指令见 `inference.py`。`order` 用于还原选项，`judged.jsonl` 是原始模型分数和输入长度，`judge_scores.jsonl` 为共同子集预测。签批缺失试验单独枚举，不把缺失解释为拒绝。
- `data/agent.jsonl` 保存 48 次新执行。`move` 为动作、单元、模式。`before` 已按本步生效参照重估，`passed` 为动作后集合。`valid` 只指目标与计划模式相同。`align` 与 `conform` 是执行器可见事件读数。两个样本空间 `mechanism` 和 `live` 中的同名键不可直接连接。
- `data/windows.jsonl` 中 `X` 为基础、G、P 三组，`y` 为五项未来结果和同版本敏感性标签。空标签排除，`fold` 为按题留出。`results/forecast.csv` 的 `split=d` 表示整族留出，`split=fold` 为主比较。`increment.csv` 的 `ref` 与 `add` 是两个完整模型名。`heldout.csv` 提供逐窗概率。`nan` 表示分母为零的未定义指标。
- `results/memory.csv` 中 `conflict_rows` 是异标签同输入组所含行数，`oracle_errors` 是禁止弃判的样本内最少错误，`correct` 是按初始值补缺的实际强判正确数。`delete.csv` 的 `named` 只看被测命名现象，`flags` 比较十二位告警任一变化。`timing.csv` 中时间单位为微秒。
- `results/software.csv` 的 `calls` 为日志里所有请求的工具调用条数，含未配对，清单分析只取可匹配的成功响应。`replay7.csv` 的 `tasks` 列实际为执行次数，每题两次。`results/bridge.csv` 的 `G` 是原先的全局版本处理，`G_scoped` 是补充的按事实来源处理，`G_ref` 是冻结的执行器记录。
- `publish.py` 复用原第七轮的报告样式和本轮 `viewer.html.in`。构建后检查本地引用与目录锚点，`viewer_test.js` 用最小 DOM 替身测试所有选项与步数，不覆盖真实浏览器排版。

## 运行前协议以外的诊断

额外报告了信息冲突下界、缺签批时的相容解释、交替循环、填充上升而验收下降、来源版本修正、跨目标窗口切片与阶段增强基线。具体读出参数、窗口版本集合、样本内冲突计算与逐项时间测量在实现时确定，未在事先协议中完全指定。弱验收、规则与真值共享规范，评审使用另一种输入形式。不作自然偏航率、一般模型能力、策略因果效应或最小充分性定论。
