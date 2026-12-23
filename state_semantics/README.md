# 第十五轮　义务拆解与语义度量可靠性

[交互实验报告](第十五轮实验报告.html) · [文字版](第十五轮实验报告.md) · [运行前方案](PROTOCOL.md) · [复核与偏离记录](VERIFICATION.md)

仅做观察性研究，复用公开模型轨迹和独立任务说明。没有调用远程模型或执行数据集内的工具操作。按题隔离的轻量分类器只用于研究误差，未部署反馈干预。冻结方案 `b527dad`，固定映射与改写 `939ac2b`，数据和结果 `a18f69f`。

## 从归档复核

在本目录运行。核心需要 Python 3.12 和 NumPy 2.5.5。页面沿用 [Pandoc 模板](../state_trajectory/report.html5)，本轮使用 Pandoc 3.9.0.2、Node 25.9.0。

```sh
shasum -a 256 --quiet -c SHA256SUMS
export VECLIB_MAXIMUM_THREADS=1
python3 -B verify.py
python3 -B publish.py --check
node check_panel.js
```

`verify.py` 在临时目录用七份无文本派生数据重建所有 CSV，逐字节比较。重建页可用 `python3 -B publish.py`。跨平台数值库可能造成末位差异。

## 原始证据

- [AgentProcessBench 论文](https://arxiv.org/abs/2603.14465)及 [RUCBM 项目](https://github.com/RUCBM/AgentProcessBench)。取 [LulaCola/AgentProcessBench 指定提交](https://huggingface.co/datasets/LulaCola/AgentProcessBench/tree/cd81f326aece8b0a3f6359e20df370690d3a98bf) 下 bfcl、tau2、gaia_dev、hotpotqa 各目录的 test.jsonl。按目录名在外部路径另存为 bfcl.jsonl、tau2.jsonl、gaia_dev.jsonl、hotpotqa.jsonl。每组 250 条。以原始助手索引对齐专家标签，严格限制一条调用与匹配回执。不保留原始消息、私人推理、调用参数和密钥。标准测试集在本轮按问题重新交叉验证，不是原榜单的独立测试。
- [GAIR/AgencyBench v2](https://huggingface.co/datasets/GAIR/AgencyBench/tree/ea9008235da1864d00380f56e48c18270e84518c) 下 data/v2/v2.jsonl 另存为 v2.jsonl。只比较文本交付项，未运行其环境。两份公开数据卡均标注 MIT，原始材料和上游条款见对应仓库，本项目仅归档派生评测记录。
- Christopher Zhang Cui、Xingdi Yuan、Ziang Xiao、Prithviraj Ammanabrolu、Marc-Alexandre Côté 的 [TALES 公开轨迹](https://huggingface.co/datasets/ccui46/tale_suite_trajectories/tree/4303a43972e43af3dbd99735b5a8f16fcaaa860d)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。沿用[第七轮固定文件](../state_trajectory/sources.py)的 alfworld.parquet，仅保存派生状态字符、数量、时间、聚类标识和散列。简单放置的 556 条运行与第十四轮重叠。

## 从固定原件复算

JSONL 原始文件共五份，`rawdir` 指向它们的目录，`alf` 指向对应 parquet 文件。需 PyArrow 27.0.0。下列命令先核对摘要，再重建归档并检查可见前缀。全部中间文件写入临时目录，不改变原始数据。

```sh
export VECLIB_MAXIMUM_THREADS=1
python3 -B verify.py --raw "$rawdir" "$alf"
```

如需保留重新生成的文件，在项目副本内依次执行。输入摘要在 [base.py](base.py) 与 [objects.py](objects.py) 中。

```sh
python3 -B collect.py "$rawdir"
python3 -B objects.py "$alf"
python3 -B outcomes.py
python3 -B classify.py
python3 -B secondary.py "$rawdir"
python3 -B diagnostics.py
python3 -B uncertainty.py
```

## 指标及数据格式

- [请求分解](results/requests.csv)用 [lexicon.py](lexicon.py) 中 40 个调用名投影成 34 个变更类型。BFCL 在已收到的各轮按题号、轮次和规范化用户文本去重，未出现的后续要求不作漏项。τ² 按实际整段可见用户发言提取，末端比较，不读取隐藏用户脚本。每题总权重为 1，集合匹配、数量匹配都先题内平均。精确率、召回按每条记录权重为题内记录数的倒数累加交集与相应分母。非空分析先过滤再重新算权重。未知样本与无分母比率用空格位表示，不按零分处理。[改写记录](results/examples.csv)以任务号连接[作者改写](reword.tsv)，不是自然用户重复采样。
- [项目交付](results/agency.csv)只按独立 Query 和 Deliverables 文本中同一文件名正则的匹配集合评分。按每个项目等权。文件哈希不保留路径。[对象结果](results/objects.csv)中的 slots 表示每步后已合格且仍保留的目标物数，plain 忽略处理条件。codes 的 G 为新增放置，L 为移除已在位对象，p 为目标相关准备，x 为其他拿取或处理，R 为连续相同命令与相同无效果回执，F 为其他无效果，点号为其余。candidates 保存时间、类别和后续同次持有中合格放置时间，0 表示没有观察到。统计准备兑现时排除移除动作。
- [专家三分类](results/m3_steps.csv)中 t0、t1、t2 为真实错误、中性、有贡献，p0、p1、p2 是预测的同样顺序。正类与推进未等同。receipt 只查显式错误，repeat 还查既往调用集合与回执集合。当前七个特征为显式错误、空响应、参数解析失败、读操作、已映射效果、输入输出长度。目标五项为类型提及及工具名、参数、回执与用户词项重叠。历史九项涉及请求与回执重现、相邻重复、工具重现、信息新颖性、前一回执重合、位置和用户轮数。累计集合只含此前符合条件的单工具步骤。词项与回执截断细节见[提取代码](collect.py)。
- [逐步预测](results/m3_predictions.csv)包含问题组、执行编号与助手步号，fold 为按问题散列的五折，group 为整类留出。模型采用逆类频率加权的三类逻辑回归，训练折内标准化，L2 系数 0.02，固定优化 160 步。没有调参。两个研究数据集合并成信息研究一类，τ² 三个领域分别留出，BFCL 整体留出。20+ 是同一批外折预测的子样本，没有另训练长度专用模型。
- [细分见证](results/m3_witness.csv)和[全体报出范围](results/scope.csv)分别回答有参考标签时的表现、未标部分带来的不确定性。在线联合模型先给三类，再分支。正类中已映射且目标词典匹配的写入才报推进，读取有新词、回执未重复且非空才报准备。预测中性的读取才报中性读取，预测错误直接报错误，其余保留未知。窄见证参考与预测共用工具角色，不能把这种结构性区分当独立发现。
- [区间表](results/intervals.csv)采用固定种子 150015，按问题、项目、游戏和种子组合聚类重抽 1,000 次。APB 聚类按问题，簇内所有步骤保留，整体按步骤计算宏 F1。比较方法在同次重抽中配对。模型未在每轮重抽时重训，区间反映冻结预测对样本构成的敏感性，未涵盖训练选择、标签和任务族抽样的不确定性。
