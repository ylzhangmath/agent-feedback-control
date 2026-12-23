# 第二十轮　联合趋势预测与概率校准

[交互报告](第二十轮实验报告.html) · [文字版](第二十轮实验报告.md) · [实验方案](PROTOCOL.md) · [拟合前实现约定](METHOD.md) · [上一轮](../state_prediction/第十九轮实验报告.md)

采集前方案提交 `9cf00fc`，拟合前约定与新题入口 `c5d78db`。模型推理与预测评测分离。需保留相邻的第七、十至十二、十四、十五、十八、十九轮等仓库文件。

## 复核

在本目录运行，使用 Python 3.12.13、NumPy 2.5.5、Pandoc 3.9.0.2 和 Node 25.9.0。已有原始执行的核对不依赖 GPU 或外网。

```sh
export VECLIB_MAXIMUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
shasum -a 256 --quiet -c SHA256SUMS
python3 -B verify.py --full --replay
python3 -B first_point.py --check
node check_panel.js
```

`verify.py` 读取全部新题的分数与动作，复原环境演化，核对中点截断、身份隔离、合格样本、相容集合、极端对数分数、误差差值和校准结果。`--replay` 在临时目录重建全部表与压缩数据并逐字节比对，跨平台浮点库和压缩库版本差异可能影响末位。`--full` 比对报告、内部链接和 SHA256。Node 用模拟 DOM 验证交互选择与渲染数据，不测试浏览器视觉排版。

## 数据和代码

- `cohorts.py` 调用[第十九轮离线采集器](../state_prediction/live.py)，只替换样本和输出位置。[本地模型元数据](data/policy.json)含权重与分词器散列、库版本和系统提示。已有运行按键跳过。需重采时在独立副本中用 `python3 -B cohorts.py /path/to/qwen`，仅在本机对工作卡做五选一推理，不执行模型生成的代码。跨设备推理不保证逐位一致。data/A、B、C 的 JSONL 结构沿用[上一轮说明](../state_prediction/README.md)。
- `events.py` 按执行阶段只编码当前信息和允许的前缀，未来事件只进标签。S、X 对零分或负分回退重新取原始分数，O 通过槽位与独立得分两轨核验。公开源沿用[得分与版本校验](../state_prediction/data/maximum.json)和[物品监测](../state_semantics/objects.py)。日志总长仅用于评价端取点和构造标签。混合缺失的入组也由评价端固定。可见下界和上界来自第十八轮规则。不能从采集到了某条轨迹推断任意缺失模式下的线上覆盖率。
- `joint20.py` 采用训练集标准化、独立二元逻辑回归及联合多项模型。自带有限内存 BFGS 和回溯线搜索，标量温度使用对数逆温度参数化。temp 和 bias 不再训练基础模型。所有方法只在训练域归一化。任务簇只用于分组和加权。`assess.py` 按簇和执行等权，重抽固定预测，报告成对 Brier 与校准差。`evaluate.py` 原位覆盖结果，优先使用临时复算。
- 可行集合是按有限事件定义构造的外包，未求解动作级可达性。观察截止之后的日程、未来模型行为以及质检标签都不能作为可行性依据。趋势分类以窗末保留为准，暂时回退并恢复不会在窗末计作回退。

## 输出字典

另表[首点权重诊断](first_point.csv)由 `first_point.py` 在主结果完成后生成。复算同一组公开折的 bias 首点读数，equal_run 以各簇内执行等权，pooled_first 沿用全程逐点权重后只保留首点并归一化。后两列为各自权重下成功和失败执行的平均合格点数。该表未参与校准器拟合和方法选择。

|文件|内容|
|---|---|
|[新题终局](results/heldout.csv) · [样本](results/samples.csv)|每题上限与步数、首次全过步号、终局。样本表中 gain 等为原始点数，rate 后缀为分层加权率|
|[拟合日志](results/fits.csv) · [一致性](results/checks.csv)|三段样本独立簇数、参数量相关输入宽度、梯度、逆温度与偏置。冲突总数按点去重，各列可重叠。raw 的保持是剩余量，允许为负，仅作诊断|
|[风险](results/risk.csv) · [配对差](results/effects.csv)|part、target、view、model 或 base/rich。分组含所有点、每条执行首点、剩余预算段和本地主题。正差为改善。NLL 按自然对数，防止取零使用 10⁻¹² 下限|
|[可靠性图数据](results/bins.csv) · [校准区间](results/calibration.csv) · [校准差](results/cal_delta.csv)|top 是趋势最高概率与实际命中。各档先保留每簇带符号的预测减实测概率质量，重抽合并后才取绝对值，避免把簇内 ECE 当成全体 ECE|
|[逐簇风险](results/task_risks.jsonl.gz) · [逐点预测](results/forecasts.jsonl.gz)|逐簇覆盖全部域。逐点为新题和 M。数组顺序为进展、保持、回退、3 步、10 步、20 步、全部预算内达标、终局全过。label 顺序为趋势 0/1/2、首达段 0/1/2/3/4、终局位|

A/B/C 为依赖、随机变更和多版协作，M 与 C 逐点配对。O/S/X 为 ALFWorld、ScienceWorld、TextWorldExpress。raw 是独立输出，repair 为局部修复，simple 为简单输入联合，joint 为扩展输入联合，temp 为温度，bias 为温度和分项偏置，history 为扩展输入加前十步后重训的未校准联合模型。临时达标后失守的 transient 直接由 ever 减 terminal，估计的是无条件事件概率。主表后的补充检查不参与选择模型。
