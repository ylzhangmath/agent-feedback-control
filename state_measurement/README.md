# 第十四轮　状态度量候选验证

[离线交互报告](第十四轮实验报告.html) · [文字报告](第十四轮实验报告.md) · [运行前方案](PROTOCOL.md) · [分域结果](results/local.csv) · [缺值结果](results/missing.csv) · [双模型盲评](results/agreement.csv) · [验证说明](VERIFICATION.md)

运行前方案提交 `dd5ddd8`，回放程序与证据提交 `5563846`。只复用历史模型执行和公开日志，新增计算、盲评和事后位置检查。A、B 组并非开放式生产任务，C 组只有交付代理，D 组无中途真值。没有人工双标、控制动作或生产线上费用。报告中“已知”指在给定观测模型下可唯一确定。

## 不需要模型或外网的检查

从本目录运行，保留仓库原有相对结构。验证环境 Python 3.12.13、NumPy 2.5.5，页面使用 Pandoc、Node 和[第七轮模板](../state_trajectory/report.html5)。盲评重放使用已冻结的分数，机器计时不作字节一致要求。

```sh
shasum -a 256 --quiet -c SHA256SUMS
python3 -B verify.py
python3 -B publish.py --check
node check_panel.js
```

`verify.py` 从旧轮原始执行复算全部检查点，在临时目录重新生成结果，逐文件核对。另从卡片文本检查参考答案能否恢复。要保留新结果，可在工作副本内按序执行 `python3 -B cards.py`、`python3 -B evaluate.py`、`python3 -B supplement.py`、`python3 -B cost.py` 和 `python3 -B publish.py`。硬件、负载和版本会影响计时，报告保留原始机器值。

## 数据来源和适用范围

- A 组来自[第七轮模型执行](../state_trajectory/executions.jsonl)和[验收函数](../state_trajectory/work.py)，复核提示摘要、动作菜单、工具回执、导出快照。B 组来自[第十一轮执行](../state_versioned/data/live.jsonl)和[物化验收](../state_versioned/workspace.py)，核对每一步原有通过集合。当前目标通过权威版本解析器提供给适配器。未测试缺失权限、版本服务失真或目标抽取。
- C 组原始材料为 Christopher Zhang Cui、Xingdi Yuan、Ziang Xiao、Prithviraj Ammanabrolu、Marc-Alexandre Côté 的 [TALES 公开轨迹](https://huggingface.co/datasets/ccui46/tale_suite_trajectories/tree/4303a43972e43af3dbd99735b5a8f16fcaaa860d)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。使用 [原固定文件摘要](../state_trajectory/sources.py)，从环境文本抽取简化的 Y、N、U 匹配码、长度、任务与散列索引，保存在 [public.jsonl.gz](data/public.jsonl.gz)。不分发原始对话或推理。与第七轮另存的数值得分序列按运行索引核对。Y 表示该步出现交付模式，N 表示未命中，U 表示适配器不能作答。只检查指定游戏，不将其外推至全部公开轨迹。
- D 组来自 tarsur385 的 [SWE-bench Verified OpenHands 轨迹](https://huggingface.co/datasets/tarsur385/swe-verified-gemini3-flash-trajectories/tree/b5515d1dce40036633293b70477f0633b24593f7)，沿用[首轮来源与许可说明](../state_pilot/README.md)。组合[第七轮事件](../state_trajectory/data/software.jsonl.gz)和[第九轮任务板](../state_alignment/results/software.csv)的非文本摘要。没有执行日志命令。

## 结果文件

- `results/trace.jsonl.gz` 每行一个检查点。`part` 为 A、B，`run` 与 `step` 定位，步从 1 开始。`phase` 为按预算的 0、1、2 三段。`gain/loss` 依次为参照、同伴、本人造成的 ID 列表。`M*_full/base` 是与参考一致的指示量，`M*_known` 是遮挡时可知，`M*_wrong` 只计确定且错的点，`M*_guess_wrong` 按缺失当未变计算。`mask` 空时未遮挡。`lower/upper` 是通过数边界，分母 `n`。条款从 0 编号。
- [完整情况](results/local.csv)、[遮挡情况](results/missing.csv)、[公开单条结果](results/public_runs.csv)、[公开分组](results/public.csv)、[软件补充对照](results/sw_proxies.csv)、[聚类区间](results/intervals.csv)。公开结果的 `first` 和 `predicted` 从 1 计步，0 表示未发生，`exact_first` 只计双方同一步首次达标。`score_adv` 从第二步起取相邻涨分。已检查首次满分都位于该运行末尾。簇数不是模型数，同一问题不同模型同簇。
- [盲卡](data/blind.jsonl)与[答案键](data/key.jsonl)分开。`data/{smol,qwen}*.jsonl` 含选项分数、输入词元数与提示序列散列，同名 JSON 为设备、版本和计时。[逐题标注](results/labels.csv)、[混淆分布](results/confusion.csv)、[轮换结果](results/rotation.csv)。需要人工复核时只分发盲卡，答案键和逐题输出不得混入待标文本。
- [联合维护计时](results/timing.csv)与[按项补值需求](results/cost_by_metric.csv)。时延为本机墙钟微秒，状态大小为紧凑 UTF-8 JSON 字节数，合同与动态状态分计，未计不可见的外部存储。

## 可选的外部输入核对与推理重采样

若已有对应版本的三份 parquet 及模型目录，可复核公开提取和实际模型输入。`rawdir` 应包含 `alfworld.parquet`、`textworld.parquet` 和 `textworldexpress.parquet`。来源与下载方法见[第七轮复现说明](../state_trajectory/README.md)。额外环境为 PyArrow 27.0.0、Transformers 5.27.1、Tokenizers 0.23.3，重采样另需 Apple MLX 0.33.0 和 mlx-lm 0.32.2。以各模型元数据中的实际版本为准。

```sh
python3 -B audit_inputs.py "$rawdir" "$qwen_dir" "$smol_dir"
python3 -B annotate.py smol "$smol_dir" "$fresh_dir"
python3 -B annotate.py qwen "$qwen_dir" "$fresh_dir"
python3 -B annotate.py smol "$smol_dir" "$fresh_dir" --rotate
python3 -B annotate.py qwen "$qwen_dir" "$fresh_dir" --rotate
```

[Qwen](data/qwen.json)和[SmolLM2](data/smol.json)的元数据给出提交号和摘要。`annotate.py` 使用本地目录、强制离线、验证权重与分词器 SHA-256，拒绝覆盖已存在的分数文件。温度不参与选择，取候选字母中最大分数。硬件变化可能造成边界分数差异。本目录不含权重或用户日志。
