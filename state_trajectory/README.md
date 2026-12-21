# 第七轮复核说明

[报告](第七轮实验报告.html) · [Markdown](第七轮实验报告.md) · [结果速查](结果速查.csv) · [观测与标签量规](观测与标签量规.md)

## 数据与版本

- [先导](PILOT.md)、[本地正式口径](PROTOCOL.md)、[公开口径](PUBLIC.md) 为过程记录，非外部预注册。先导与正式实例分离。查看主比较后追加的分析见 [FOLLOWUP](FOLLOWUP.md)，以及模板合并、非线性读出、阶段切换、补充全部前缀和计时。后加分析不能升级为预先确认的证据。
- `pilot.jsonl`、`executions.jsonl` 为本轮新采样。每个 log 元组依次为输入散列、输入词元数、五个选项的 logits、五个选项的总概率质量、选中序号、工具参数、返回、更新后工作区散列。菜单与输入可由 [work.py](work.py) 重建。工作区是合成的，实际推理由本地 [Qwen3-0.6B-4bit](https://huggingface.co/mlx-community/Qwen3-0.6B-4bit/tree/73e3e38d981303bc594367cd910ea6eb48349da8) 完成。模型版本与依赖见 [worker.json](worker.json)。
- [TALES 公开轨迹](https://huggingface.co/datasets/ccui46/tale_suite_trajectories/tree/4303a43972e43af3dbd99735b5a8f16fcaaa860d)，Christopher Zhang Cui、Xingdi Yuan、Ziang Xiao、Prithviraj Ammanabrolu、Marc-Alexandre Côté，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。参见 [论文](https://arxiv.org/abs/2504.14128) 和 [项目](https://github.com/microsoft/tale-suite)。选用四个环境的正式日志。此处保存了派生的分数序列、交互特征、名称、哈希标识和文本投影，未附原始回复或推理过程。固定版本与 SHA-256 见 [sources.py](sources.py)。
- [tarsur385 的 SWE-bench Verified 轨迹](https://huggingface.co/datasets/tarsur385/swe-verified-gemini3-flash-trajectories/tree/b5515d1dce40036633293b70477f0633b24593f7) 按 [首轮归档](../state_pilot/README.md) 记录的版本和 [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0) 来源说明。只保留工具特征和验收标签。软件脚本要与首轮目录保持相对位置。没有运行日志内的命令。
- `data/*.jsonl.gz` 为去除原文的派生事件，`data/*.npz` 为前缀、标签或词袋。`results/*_task_y.npz` 包含按题留出的主预测，数组顺序与各来源数据一致。`*_selection.csv` 给出每折训练内选择。`*_metrics.csv` 和 `*_contrasts.csv` 区分拆分模式、目标、分层、比较对象和配对差。`*_switch.csv` 中 changed 和 repeat 仅比较相邻采样点，`*_coverage.csv` 统计到达阶段的运行。`*_pairs.csv` 中 G、R、F 列分别是涨分次数、动作数减唯一动作数和无效反馈数。两条记录可共享前缀，不能把配对数当独立样本数。
- 速查表第一个差值为仅截面误差减去加历史误差。单组列以 S 为参照，禁用列以训练内允许任意组合为参照，递推和三步列以完整近期组为参照。正号分别表示改善或额外损失。空白表示无法估计。门槛列只按区间和稀疏规则分类，不能替代成本和可推广性判断。

## 复核已保存的结果

从本目录运行。先核对归档。若希望重新生成结果，请在保留相对目录结构的副本中运行，计时有波动，部分二进制输出也可能因平台变化而产生不同摘要。使用 Python 3.12.13 和 NumPy 2.5.5 。派生数据复算无需网络、模型或 GPU。

```sh
shasum -a 256 -c SHA256SUMS
export VECLIB_MAXIMUM_THREADS=1
python3 -B extract.py pilot executions
python3 -B features.py pilot executions public
python3 -B fit.py pilot executions public
python3 -B summarize.py pilot executions public
python3 -B followup.py public executions
python3 -B stress.py public executions
python3 -B diagnostics.py public executions
python3 -B phasecheck.py executions pilot public
python3 -B memory.py public executions
python3 -B software.py
python3 -B validate.py pilot public executions
python3 -B overview.py
pandoc 第七轮实验报告.md -o 第七轮实验报告.html --standalone --toc --toc-depth=2 --section-divs --template=report.html5 --metadata title='当前任务截面能否替代近期历史？'
```

`validate.py` 复核所有标签、折划分、留出预测范围、选择结果和总体误差。从无未来信息的截断副本重新计算全部本地和间隔抽取的公开前缀特征。`extract.py` 另做本地日志逐步重放和两种里程碑计算的一致性检验。`memory.py` 的计时使用已有编码事件，未计文本抽取、哈希、模型推理、远程查询、磁盘及其他工作。

## 需要从原始材料重建时

附加依赖 PyArrow 27.0.0。指定独立的原始数据目录，在上述步骤之前重建公开事件，特征生成之后、追加分析之前重建词袋。软件文件通过首轮固定摘要复核。

```sh
rawdir="$(mktemp -d)"
python3 -B sources.py "$rawdir"
python3 -B extract.py "$rawdir"
python3 -B features.py public
python3 -B textcheck.py "$rawdir"
curl --fail --location 'https://huggingface.co/datasets/tarsur385/swe-verified-gemini3-flash-trajectories/resolve/b5515d1dce40036633293b70477f0633b24593f7/data.jsonl' -o "$rawdir/oh.jsonl"
python3 -B software.py "$rawdir/oh.jsonl"
```

如另行采样，在新目录中保留 `work.py`、`collect.py` 和相邻的 `../state_branches`，使用与 worker.json 一致的本地模型环境，执行 `python3 -B collect.py 模型目录 --pilot` 与 `python3 -B collect.py 模型目录`。原目录会跳过已完成的运行。重采样可能受浮点精度和批次影响。报告使用封存日志重放。
