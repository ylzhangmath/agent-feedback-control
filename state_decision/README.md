# 第二十一轮　面向决策时刻的条件校准

[交互报告](第二十一轮实验报告.html) · [文字报告](第二十一轮实验报告.md) · [采集前方案](PROTOCOL.md) · [拟合前约定](METHOD.md) · [第二十轮](../state_calibration/README.md)

方案提交 `75545e9`。已开始新题采集、尚未预测拟合时，提交 `cc2d188` 固定计算细节。延用仓库内前轮代码与归档。保留相邻目录，不需要重新下载语料或执行 Agent。

## 复核

在本目录运行。归档环境为 Python 3.12.13、NumPy 2.5.5、Pandoc 3.9.0.2 和 Node 25.9.0。不同版本的浮点、压缩和排版实现可能影响逐字节比对。

```sh
export VECLIB_MAXIMUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
shasum -a 256 --quiet -c SHA256SUMS
python3 -B verify21.py --old --replay --full
python3 -B supplement.py --check
node check_panel.js
```

- `verify21.py` 重放 106 条完整执行与 40 条三步分支，核对前缀截断、分叉前状态和预测相同、逐组误差、配对差值、拒答和门槛嵌套。`--old` 对照与第二十轮重叠的全部公开检查点。`--replay` 在临时目录重做模型拟合与审查并与 results 逐字节比较。`--full` 重建并比对 HTML、内部链接与校验和。`evaluate21.py` 直接运行会覆盖结果。`check_panel.js` 使用模拟 DOM，未检查浏览器视觉布局。
- `source21.py` 复用[第十九轮采集器](../state_prediction/live.py)和本地 MLX 设备。新推理只用于合成工作卡的动作选择。A、B、C 沿用[原始字段](../state_prediction/README.md)。D 以 B 相同键保存第 30–32 步，与 B 的前 29 步合成。`data/policy.json` 记录权重、分词器、温度和依赖。若要重采，在数据目录为空的独立副本运行 `python3 -B source21.py /path/to/qwen`，保留短轨迹档案。已存在的题会跳过。
- 公开数据来自[第七轮 TALES 档案与出处](../state_trajectory/README.md)，原数据 [TALES](https://huggingface.co/datasets/ccui46/tale_suite_trajectories/tree/4303a43972e43af3dbd99735b5a8f16fcaaa860d) 由 Christopher Zhang Cui、Xingdi Yuan、Ziang Xiao、Prithviraj Ammanabrolu、Marc-Alexandre Côté 发布，采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本轮 `data/short.jsonl.gz` 在 ALFWorld 11–19 步 Pick 任务上复用[原槽位解析器](../state_semantics/objects.py)，只增存散列、数量、动作码与槽位序列。仅重验转换时需要原始文件和 PyArrow 27.0.0，运行 `python3 -B short21.py /path/to/alfworld.parquet --check`。
- `cuts.py` 生成前缀、时点和四段隔离，`predict.py` 复用第二十轮掩码和正则化联合模型，`metrics.py` 用等价多项抽样计数重抽任务簇。`gate.py` 先按独立审查集生成标记，随后才在测试结果上评分。`supplement.py` 是事后配对区间和游戏内异质性诊断。没有用它重选模型或门槛。

## 输出字典

|文件|说明|
|---|---|
|[划分](results/splits.csv) · [拟合](results/fits.csv) · [约束](results/checks.csv)|fresh 本地，seed 同游戏新种子，game 整游戏留出。B 的 test 在这些表中包含 D 的重建记录，切点对照与主风险仅用 B 常规执行。fits 中 fallback 为退回 point，parameters 首项为对数逆温度，余下是偏置|
|[分层结果](results/risk.csv) · [方法差](results/effects.csv) · [分簇加总](results/groups.csv)|主键为 part、mode、view、target 和 model。trend 三项平方和、三项 ECE 均值，其他行逐事件。run_mean 在全程按执行等权评价，long10 和 short10 只供事后分析。groups 中时点同名即 matched。support 只指正负支持量，不代表通过审查|
|[审查集](results/audit.csv) · [测试档位](results/cells.csv) · [覆盖和风险](results/gate.csv)|bin 从零计数，宽 .2。all 的 zone 为早中晚 0/1/2，其他为 0。结构性零值不进入经验分母 n。accepted、unseen、fallback、unsupported、uncertain 互斥。bad 为超差档点占比，bad_big 限至少十执行档。stat 字段忽略任务族限制。缺值留空。计数以未舍入结果生成|
|[逐点读数](results/local.jsonl.gz) · [压力测试](results/stress.csv) · [分叉逐对](results/pairs.csv)|local 的 truth 是[状态编号](../state_calibration/events.py)从 0 开始，pred 依次是进展、保持、回退、三步、十步、二十步、预算内达标、终局。phase_ok 为持续监控终局的 10 个百分点标记。D 仅测试隐藏变化下沿用旧规则的情况，若变化事先已知应拒绝外推|
|[补充配对](paired_change.csv) · [细分诊断](results/subgroups.csv)|事后对全部分支及第 29 步共同合格者分别配对重抽 2,000 次，固定随机种子 21。对已放行终局读数按具体任务、时段和档位合并外折。报告只对至少十执行的细分档汇总超差率|

## 核对记录

前缀对照发现 O 的第一步停滞计数与旧口径差一，已恢复原定义。B 的两条路径共用测试折，另存分支标记。首次审查时本地新题被按题号当作新任务族，已恢复到约定的主题级审查并增加断言，修正前后 risk 与 effects 文件完全相同。测试残差核算另将未覆盖任务与已覆盖任务分开。复算与报告均使用修正后的文件。
