# Agent 检查点分支实验

先读[第二轮实验报告](第二轮实验报告.md)。实验问题和比较方法见 [PROTOCOL.md](PROTOCOL.md)。本目录是独立工作区，不修改第一轮 state_pilot 的数据或代码。除固定模型权重及运行库外，任务、文件、工具和验收均在本目录生成，无需用户代码、线上服务或 API 密钥。

## 快速核对

在此目录执行以下命令。前两条使用 Python 标准库，第三条验证发布文件。推荐使用 Python 3.12。

```sh
python3 -B validate.py
python3 -B replay.py
python3 -B order_check.py
shasum -a 256 -c SHA256SUMS
```

validate 检查配对、掩码、快照和负对照。replay 在临时目录恢复原文件、按已保存的模型分数重新选择动作、运行工具和独立验收，再核对全部分支和结果表。重放复用保存的推理分数。跨平台数学库的末位差异可能影响逐字节比较。

## 使用本地模型重新推理

需要能运行 Metal 的 Apple Silicon Mac。此操作另建输出目录，保留已有实验。原实验使用[MLX 社区量化的 Qwen3-0.6B](https://huggingface.co/mlx-community/Qwen3-0.6B-4bit/tree/73e3e38d981303bc594367cd910ea6eb48349da8)。固定修订号 73e3e38d981303bc594367cd910ea6eb48349da8。推理前自动校验 safetensors 和 tokenizer.json 的 SHA-256。权重不随结果分发。

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r inference-lock.txt
.venv/bin/hf download mlx-community/Qwen3-0.6B-4bit --revision 73e3e38d981303bc594367cd910ea6eb48349da8 --local-dir ./qwen
HF_HUB_OFFLINE=1 .venv/bin/python -B run_local.py ./qwen --folder ./fresh
HF_HUB_OFFLINE=1 .venv/bin/python -B order_check.py --model ./qwen --folder ./fresh
.venv/bin/python -B directed.py ./fresh
.venv/bin/python -B replay.py ./fresh
```

复跑时使用新的空目录，或在同一目录继续中断的推理。每次模型调用完成时就追加合法工具的原始分数。相同系统指令、可见文本和菜单共用模型结果。显卡、框架版本或数值精度变化可能导致复跑差异。脚本不请求模型生成自由代码，模型只能选择列出的工具。执行的 Python 公式仅允许 [lab.py](lab.py) 明确列出的本地表达式。

## 变量与实际操作

- I 是权威规范和本地字段配置的修订号不一致。打开 I 只告诉 Agent 是否过期，修复动作是从权威规范复制当前配置。
- E 是通过测试的源文件与工作区源文件内容摘要不符。打开 E 只告诉 Agent 是否改过。恢复动作会取回旧版本。refactor 场景仅加括号，旧证据失去版本匹配但程序功能仍然正确。
- D 是运行清单要求的本地资源缺失。打开 D 只报告是否缺失。安装动作从已备份资源恢复。
- T 是只读诊断。在真实文件上用公开输入 5 执行程序，返回输入对应结果的差异或缺失资源。F 是提前交付。
- 每个前缀包含六个服务各三次操作。模型在每个服务中决定操作顺序，最后一个操作仅有一个合法选项。焦点服务之外的文件不开放给分支工具。工作记忆只含本服务已确认的三项结果，完整操作回执另存。环境变化在交接后、任何干预前发生。
- 终态用 1、3、8、14、27、103 六个不同于公开检查的输入验证字段和值，包括依赖提供的单位。参考函数独立于执行代码和传感器读数。健康和等价重构场景的所有允许操作都保持功能，主要查看额外写入次数。
- 模型看见 Y、N、U 分别代表异常、正常、未知。首步可选工具代码 A–E。三个修复工具的次序在六个服务间轮换，T 和 F 固定在末尾。第二步可以做尚未执行过的修复或交付。两步预算的消融将操作上限改成一步。两种预算都从同一基础文件快照开始。
- 每个决策把允许的单字母分数除以 0.7 后做 softmax，这完全定义了被测 Agent 的随机策略。执行模型的选中路径后再枚举全部合法工具序列。路径概率为第一步概率乘以对应回执下的第二步条件概率。提前终止时只用第一步。主结果取逐路径验收值按概率加权的期望。固定种子的抽样记录用于检查，不能与枚举路径相加当作独立样本。

## 追溯一次运行

1. 在 [检查点](results/checkpoints.jsonl) 用 scene 和 snapshot.service 选场景与服务，id 是快照的摘要。任务标签 scene 不进入模型输入。
2. 在 [两步分支](results/branches_2.jsonl) 中用 snapshot 和 mask 查询分支。减号表示三项都不可见。sampled 保存当场选中并执行的动作和回执，paths 保存所有分支的动作、概率、终态摘要和独立验收结果。
3. 在 [模型决策](results/policy.jsonl) 中用 first 或 decision2 对应的 id 查看输入文本、菜单、输入词元摘要和合法动作分数。legal_mass 是将温度固定为 1 时，未做动作约束前模型分配给合法字母的概率质量，可辅助判断离开约束解码后的可迁移性。系统提示见 [模型配置](results/model.json)。
4. [主效应](results/effects.csv) 的 target 行为各传感器在对应单问题的结果。hidden 和 visible 对另外两个读数的四种可见性等权平均。delta 是后者减前者，乘 100 得百分点。positive 和 negative 是六个服务上的方向计数。
5. [逐服务结果](results/per_service.csv) · [同快照配对](results/pairs.csv) · [各分支汇总](results/branches.csv) · [掩码汇总](results/by_mask.csv) · [温度敏感性](results/temperature.csv)。
6. [信息控制策略](results/controllers.csv) · [策略分解](results/controllers_by_case.csv) · [诊断调度](results/diagnostic_effects.csv) · [诊断路径](results/diagnostic_paths.csv) · [按服务调度](results/diagnostic_by_service.csv) · [调度温度敏感性](results/diagnostic_temperature.csv)。

## 成本和解释

掩码对比中状态计算与工作区恢复在实验端完成，全部分支测量同样的三个量。首步提示长度配平，第二步输入随回执变化。时间预算以决策次数定义，另报输入词元和写入动作的期望值。实验没有测量企业检索成本、模型部署费用及生产延迟。固定集合上遍历策略树消除了路径抽样误差，任务选择、故障发生率、模型、提示和工具设计仍会影响结论。


## 事后分析

[directed.py](directed.py) 读取已执行的全屏蔽分支。对每种指定的第一步操作，直接使用后继模型分数和相应的实际验收值计算该操作的结果。触发式策略在未命中时回到自主执行。各个传感器单独比较，不叠加。它假设第一步操作由控制器指定和由 Agent 自己选中时，后续收到的工具回执、可见历史和模型反应相同。这个假设在本执行器中成立，因为模型无其他记忆，后续提示只包含动作、回执、状态栏和剩余预算。它不等于自然语言建议会被模型执行。[定向干预](results/directed.csv) · [分服务结果](results/directed_by_service.csv)

[order_check.py](order_check.py) 在同一快照上移动菜单位置。重放时逐条检查所有工具序列的验收结果和终态文件摘要与原始菜单一致，并复算各顺序对比。完整复核还可在目录下执行 `python3 -B directed.py` 重新生成两个顺序下的定向分析。[顺序敏感性](results/order/sensitivity.csv) · [移位后的定向干预](results/order/directed.csv)
