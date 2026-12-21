# 反馈控制研究 · 最小充分状态 v0.1

先读[首轮研究报告](首轮研究报告.md)。[设计记录](PROTOCOL.md)区分了主检验和看过案例后增加的探索分析。

## 离线复现

在本目录使用 Python 3.11 或更高版本，仅依赖标准库。已在 Python 3.14.4 验证。无需下载原轨迹即可从特征表重算全部结果。

```sh
python3 -B reproduce.py
```

脚本会重写 results 下同名的派生 CSV 表并运行八项测试。只运行测试可用以下命令。

```sh
python3 -B -m unittest -v test_pilot
```

### 数据和字段

- `data/checkpoints.csv` 只含公开样本键、步号和七个在线二元特征。source、task、arm、repeat 是关联键，未作为模型输入。各步单独训练。无回答文本、源码或命令。
- `data/outcomes.csv` 独立保存验收标签、歧义标记和配对交互总数。仅 resolved 计为通过。总数用于样本审计，不参与预测。
- `data/repo_edit.csv` 是仅用于第 20 步探索分析的仓库编辑标记和步号。只覆盖 OpenHands。
- `data/audit.json` 汇总工具类型和配对异常。OpenHands 按调用 ID 配对，Delphi 用相邻消息配对。两组都排除终止动作。检查点包含第 k 个配对产生的返回值。
- `wrote` 与 `checked` 根据结构化工具类型及命令正则识别写入、测试或复现尝试。混合命令优先算写入。识别不完整，可能把临时文件写入当作修改，也可能漏掉自定义检查。
- `post_check` 与 `post_ok` 表示最近写入后出现检查，以及最近一次此类检查返回零。新写入清零这两个状态。零退出码只代表进程信号。
- `recent_error` 与 `repeat4` 统计最近四个配对中非零返回和工具加完整参数的精确重复。多次检查的重复本身可以合理。`multi_write` 表示累计至少两次写入尝试。
- `evaluate.py` 固定按问题 ID 的 SHA-256 整数模 5 分折，使用未经标准化的二元特征。训练目标为逐运行对数损失之和加 4/2 倍的非截距系数平方和。评价时按任务等权。重抽样种子 4027。
- `audit_pairs.py` 复核同题的状态碰撞，并将产生特征假设的任务从探索分析中移除。
- `controlled.py` 枚举模型完全公开的迁移环境。观测、动作、寿命及验收规则详见报告。其结果不能推算真实模型收益。

### 结果索引

| 文件 | 内容 |
|---|---|
| [cohorts](results/cohorts.csv) | 样本规模及配对步数 |
| [scores](results/scores.csv) · [contrasts](results/contrasts.csv) · [predictions](results/predictions.csv) | 前缀预测、区间及逐样本折外概率 |
| [pairs](results/pairs.csv) · [case_pairs](results/case_pairs.csv) | 各表示下的同题配对及六对复核样本 |
| [exploratory](results/exploratory.csv) · [exploratory_predictions](results/exploratory_predictions.csv) | 仓库编辑字段的探索分析 |
| [context_policy](results/context_policy.csv) · [context_by_task](results/context_by_task.csv) | 跨重复上下文选择 |
| [finite_histories](results/finite_histories.csv) · [finite_responses](results/finite_responses.csv) | 受控环境的历史及所有分支，动作顺序 N、G、S |
| [finite_comparison](results/finite_comparison.csv) · [finite_policies](results/finite_policies.csv) | 控制状态合并及固定策略比较 |

## 原始来源与重新提取

1. [Aayam Bansal 与 Ishaan Gangwani，Delphi executable-pilot agent trajectories](https://huggingface.co/datasets/aayambansall/delphi-benchmark-traces/tree/3f430342a2e24111f9573e70d2e4fcdec5aa406a)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。来自其 2026 年论文 *Where Do Context-Engine Gains Come From?*。取原索引的验收信息和轨迹工具事件，转成派生特征。上游代码仍保留各自许可。
2. [tarsur385，SWE-bench Verified — Gemini-3-flash agent trajectories](https://huggingface.co/datasets/tarsur385/swe-verified-gemini3-flash-trajectories/tree/b5515d1dce40036633293b70477f0633b24593f7)，数据卡标注 [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0)。从原始调用回执提取二元特征，保留公开问题 ID、样本编号和验收标签。本目录仅附派生统计数据。

如需从原始轨迹验证特征提取，可在空的临时目录下载两个公开快照。以下命令从本项目目录运行，原仓库仅以 git 对象方式读取，无须执行下载的源码。Delphi 需包含指定版本的 Git 对象。提取器会检查索引和数据文件的 SHA-256。经网络获取的原始数据没有放进工作区。

```sh
rawdir=$(mktemp -d)
git clone --no-checkout https://huggingface.co/datasets/aayambansall/delphi-benchmark-traces "$rawdir/delphi"
curl --fail --location 'https://huggingface.co/datasets/tarsur385/swe-verified-gemini3-flash-trajectories/resolve/b5515d1dce40036633293b70477f0633b24593f7/data.jsonl' -o "$rawdir/oh.jsonl"
python3 -B extract.py "$rawdir/delphi" "$rawdir/oh.jsonl"
python3 -B audit_pairs.py --rebuild "$rawdir/oh.jsonl"
python3 -B reproduce.py
```

`SHA256SUMS` 保留本次生成的脚本、文档、数据和结果的摘要。在 macOS 上用 `shasum -a 256 -c SHA256SUMS` 检查。更换 Python 版本或数学库可能引起末位浮点差异。
