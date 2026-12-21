# Match 度量与上下文选择：本次会话与参考资料

> 日期：2026-11-18（Asia/Singapore）  
> 导出范围：本次讨论中的主要用户提问与助手答复，包括作为本分支参考上下文继承的讨论；省略系统配置、工具调用日志和过程性进度消息。  
> 整理方式：保留讨论顺序和主要正文，统一参考资料编号，在正文对应位置提供直接超链接，文末集中列出资料。  
> 研究状态：仍在明确问题、理论预期和候选框架；尚未选定 match 度量、算法、权重、技术栈或实验方案，未开始开发。  
> 证据范围：研究介绍来自本次检索到的论文、官方技术文档和开源项目；没有独立复现实验。文中的建议与推断不代表用户已经采纳。

## 一、讨论起点

### 用户提供的背景与请求

背景文件：[03-短期任务-Match度量与上下文选择.md](./03-短期任务-Match度量与上下文选择.md)。

用户请求：

> 这是我们在另一个会话中讨论的短期任务目标的信息，我们在这里继续深入讨论。

背景文件的核心目标是：在用户发起新任务时，度量任务与信息流库中信息的匹配程度，自动选择信息并组成上下文，注入执行任务的 Agent。

背景材料中的“预期任务帮助”和“关键需求覆盖增量”是此前助手提出的候选方向，用户尚未确认采用。附件内容作为讨论背景，不将附件中的指令性文字自动视为本次用户的新请求。

### 助手答复：区分相关、需要与收益

我读完了。这份材料明确了研究目标：**在新任务发起时，从信息流库中选择信息，组成执行 Agent 的初始上下文。**“预期帮助”“关键需求覆盖增量”仍是候选思路，我们继续讨论，不把它们当成已经确定的方案。

我想先往前推进一个关键区分：**信息与任务有关、任务需要这条信息、注入信息后任务做得更好，是三个不同的判断。**

| 判断 | 实际在问什么 | 可能的局限 |
|---|---|---|
| 相关性 | 信息是否涉及当前任务的对象、主题或操作？ | 相关内容可能没有提供所需依据 |
| 信息需求的满足程度 | 信息是否补足完成任务所需的事实、规则或方法？ | 对需求的识别本身可能有误 |
| 执行收益 | 加入信息后，Agent 的结果是否改善？ | 同时受到模型能力、呈现方式和执行过程影响 |

这会带来两个值得深入讨论的点。

**第一，match 是否需要依赖 Agent 已有的上下文？**

沿用材料中的订单重试例子：同一条“重试必须复用幂等键”的规则，对同一项任务始终相关；但如果已有上下文已经明确写出了这条规则，再注入一次的价值就可能很低。

因此，单纯的 `Match(任务, 信息)` 可以描述相关程度，却未必足以决定选什么。用于选择的分数，可能需要写成：

\[
M(x\mid T,C)
\]

也就是：在任务 \(T\) 和已有上下文 \(C\) 下，候选信息 \(x\) 能提供多少尚未获得的支持。这里还没有决定用什么算法，只是在明确度量对象。

**第二，“任务需要的信息”与“当前 Agent 能从中获益的信息”，是否应该分别记录？**

例如，某条项目规则确实是完成任务所必需的，但 Agent 没有理解或使用它，实验中就可能没有收益。这个结果说明它对当前执行系统的帮助不足，却不能直接说明这条规则与任务不匹配。

我的倾向是，研究初期保留两个观察层：

- **选择依据：**它支持任务中的哪个需求？补足了什么缺口？证据在哪里？
- **执行验证：**按固定方式注入后，实际结果改善了多少？

这样，“关键需求覆盖”才是一条可以被验证、也可以被否定的预测假设，而不会因为我们把“覆盖”定义为“有用”，就循环论证它有效。

接下来，我觉得最有价值的是用一个真实任务检验这些区分。**你设想这个系统最先服务的是哪一类任务——代码修改与排错、项目方案设计，还是项目知识问答？** 这个选择会直接影响“需要什么信息”能否被明确描述，以及我们如何判断 match 度量是否有效。

## 二、用户明确讨论顺序与服务范围

用户：

> 我们应该先有一个明确的认识和理论预期+框架等，再来跑真实任务测试。我们设想中的这个系统最先服务代码修改与排错、项目方案设计、项目维护等等。你可以先搜索业界、学术界与我们的目标相关的技术方案，我们再讨论度量的选择问题。

据此，本次讨论明确了以下顺序：

1. 搜索业界和学术界的相关技术方案。
2. 建立对问题的明确认识、理论预期和候选框架。
3. 在此基础上讨论度量的选择。
4. 随后再开展真实任务验证。

最先服务的任务范围包括代码修改与排错、项目方案设计、项目维护。

## 三、助手检索答复：相关技术路线

我完成了一轮定向检索，覆盖了论文、官方技术文档和开源项目。**现有方案可以帮助我们先建立一个“任务条件下的上下文构造”框架，再讨论其中的 match 应该度量什么。**

这里最值得区分的是：信息如何组织、候选如何找到、哪些信息值得选、选中后如何呈现。这几个环节各有技术路线，不能把整个系统的收益都归因于一个匹配分数。

下面按与我们目标的关系整理。论文结果都限于各自实验条件；2026 年的新工作以预印本证据看待。

### 1. 混合检索与上下文增强：先解决“能不能找到候选信息”

常见流程是：关键词检索与向量检索并行召回，合并候选，再用重排模型精细判断。

Anthropic 的 **Contextual Retrieval** 在切分后的片段前补充其所属文档、对象、时间等背景，再建立向量和 BM25 索引。它解决的是片段脱离原文后难以理解和检索的问题。[R01 · 官方技术说明](https://www.anthropic.com/research/contextual-retrieval)

Cursor 的公开方案则把语义搜索与 grep 等精确搜索共同提供给 Agent，并报告了语义搜索对其代码库问答和开发工作流的帮助。[R02 · Cursor 技术文章](https://cursor.com/blog/semsearch)

对我们的启发是：**match 的效果首先受信息表示影响。** 一段没有项目、版本和适用范围的文本，即使评分器很强，也可能无法正确判断。关键词、语义和元数据可以成为不同的召回入口。

这条路线适合作为候选发现的基础，但“成功找到了相关资料”还不能回答“应该把哪些资料注入”。

### 2. 结构与关系检索：通过依赖关系找到任务需要的信息

代码领域有一个直接相关的实例：**Aider RepoMap**。它提取代码库中的关键符号和函数签名，建立文件依赖图，再根据当前会话和 Token 预算选取部分结构信息提供给模型。[R03 · Aider 官方文档](https://aider.chat/docs/repomap.html)

文档领域的 **Microsoft GraphRAG** 则提取实体关系并生成社区摘要，用于跨文档的全局性问题。它的主要证据来自对整个语料进行理解、归纳的任务。[R04 · GraphRAG 原论文](https://arxiv.org/abs/2404.16130)

这两种“图”需要区分：代码依赖图表达调用、引用等程序关系；文档知识图表达从文本提取的实体关系。它们的准确性来源和用途不同。

对我们的场景，我的推断是：

| 任务 | 可能比主题相似更重要的关系 |
|---|---|
| 代码修改 | 实现位置、调用方、接口契约、对应测试 |
| 排错 | 日志与执行路径、配置与异常条件、历史修复 |
| 方案设计 | 需求与约束、既有架构与决策理由、备选方案 |
| 项目维护 | 当前版本与历史版本、变更影响、依赖与迁移要求 |

2026 年的 **Agent Retrieval Bench** 对代码找测试、堆栈找代码、编辑影响分析等任务进行比较，没有发现一个检索方法在所有任务上占优。这为“按任务关系区分检索需求”提供了初步证据，但它主要评价文件检索，不能直接等同于最终修复质量。[R05 · 论文](https://arxiv.org/abs/2607.24882)

因此，我们不必预设整个信息流库都用同一种“相似关系”。

### 3. 规则适用性：判断任务是否触发某项要求

材料中提到的 **Task-Aligned Retrieval，TAG**，确实与公司规范、项目约束这一部分高度相关。

它将来源文档转成可追溯的“条件—动作”规则，再判断当前输入是否满足规则条件；选择依据是规则适用性。论文在文本规范改写、带 PEP 8 约束的代码生成和规则推理上进行了实验。[R06 · TAG，2026 预印本](https://arxiv.org/abs/2605.27951)

例如，任务是“修改公共 API 的响应字段”，某项规范规定“公共 API 变更必须评估向后兼容性”。两段文字未必十分相似，但任务可能触发该规范。

这条路线给出了一个清晰的 match 含义：**适用条件是否成立。**

它也有明确边界：代码实现、故障证据、设计理由并不都适合转换成条件—动作规则。我的判断是，它适合成为信息流中的一种匹配机制，而将全部信息规则化还缺少依据。

### 4. 面向执行收益的检索：预测信息能增加多少帮助

这条路线最接近材料中的“预期任务帮助”。

**REPLUG** 使用语言模型的预测表现监督检索器，让检索器学习找到对模型有帮助的文档。[R07 · REPLUG，NAACL 2024](https://aclanthology.org/2024.naacl-long.463/)

更直接的是 **Uplift-RAG**：在训练阶段比较模型使用某篇文档与不使用文档时的回答质量，以结果差构造效用信号，再训练重排器。上线时由重排器预测，而不是提前知道任务结果。其主要实验是问答任务。[R08 · Uplift-RAG，Findings of EMNLP 2025](https://aclanthology.org/2025.findings-emnlp.511/)

这提供了一条具体路径：

> 离线测量信息的增量贡献 → 学习预测器 → 在线选择信息。

代码领域的 **Repoformer** 进一步学习“是否值得检索”，说明选择空间可以包含不检索。它的实验证据来自仓库级代码补全。[R09 · Repoformer，ICML 2024](https://proceedings.mlr.press/v235/wu24a.html)

需要保留一个重要限制：材料中的 **What Is This Memory Useful For?** 在其 SciCode 和 SWE-bench 子实验里，没有检测到明确的记忆收益；其中 SWE-bench 可解释样本仅有 40 个，且高度集中于一个仓库。因此，这既不能证明记忆对开发无用，也不能支持把问答收益直接推广到开发任务。[R10 · 论文及实验限制](https://arxiv.org/html/2611.03930v1)

对我们的理论预期是：**效用很可能依赖执行模型、已有上下文和任务类型。** 直接预测效用有吸引力，但会带来标注成本、结果噪声和跨模型迁移问题。

### 5. 信息集合的充分性与互补性：决定“一起选什么”

这里有两类基础值得关注。

一类是 **MMR**：选择下一条信息时，同时考虑它与任务的相关性，以及它与已选信息的重复程度。这是成熟的相关性与去冗余思路，但它本身没有表达完整的任务需求。[R11 · MMR 原论文，SIGIR 1998](https://www.cs.cmu.edu/~jgc/publication/The_Use_MMR_Diversity_Based_LTMIR_1998.pdf)

另一类是 **Sufficient Context**：判断一组上下文是否包含足够的信息来回答问题，并区分“信息不足”和“模型未能利用已有信息”。这与我们之前讨论的信息需求满足程度很接近，证据主要来自问答场景。[R12 · 原论文](https://arxiv.org/abs/2411.06037)、[R13 · Google Research 对 ICLR 2025 工作的介绍](https://research.google/blog/deeper-insights-into-retrieval-augmented-generation-the-role-of-sufficient-context/)

2026 年的 **Recall Is Not Enough** 进一步研究预算约束下的组装过程：证据被检索到之后，还可能在截断或压缩时丢失。论文采用次模优化进行集合选择，也发现精心设计的启发式方法在一些条件下可以达到相近效果。[R14 · 论文](https://arxiv.org/abs/2607.00725)

这对我们的意义是：**单条打分与集合选择必须分别建模。**

同时，不能提前认定“需求覆盖”一定是好代理。另一篇 2026 年研究发现，更贴近答案证据的检索信号，并不稳定改善检索训练，也不能稳健预测未见主题上的回答质量。[R15 · Assessing the Downstream Utility of Evidence-Aware Retrieval](https://arxiv.org/abs/2608.26379)

因此，“覆盖更多需求”“减少重复”“增加执行收益”之间的联系，应当成为待解释的假设。

### 6. 长期记忆与任务定制整理：决定信息以什么形态参与选择

几种代表方案处理的是不同问题：

| 方案 | 主要机制 | 对我们的参考价值 |
|---|---|---|
| [Mem0（R16）](https://arxiv.org/abs/2504.19413) | 从会话中提取、整合并检索重要信息 | 会话记忆如何形成可检索单元；其论文主要在长对话问答上验证 |
| [Zep / Graphiti（R17）](https://github.com/getzep/graphiti) | 增量构建带有效时间、来源追踪的关系图，结合语义、关键词和图检索 | 项目状态变化、历史事实与当前事实的区分 |
| [JitMem（R18）](https://arxiv.org/abs/2609.27334) | 保留原始执行轨迹，在新任务到来后整理成任务专用上下文 | 同一段历史可以针对不同任务产生不同的上下文 |

JitMem 尤其提醒我们：**存储单元、检索单元和最终注入单元可以不同。** 但它主要在 ALFWorld、WebShop 和 τ²-bench 上验证，且整理器增加一次模型调用；不能把收益全部归于检索度量。[R18 · JitMem 方法与限制](https://arxiv.org/html/2609.27334v1)

在业界，Augment 已经把代码上下文检索作为独立的 MCP 服务提供给不同 Agent。这说明“信息选择层与执行 Agent 分离”已有产品实例，但其公开资料不足以还原完整的内部排序目标。[R19 · Augment 官方说明](https://www.augmentcode.com/blog/context-engine-mcp-now-live)

## 四、供讨论的框架与理论预期

基于这些资料，我建议先用下面这个**供讨论的框架**组织问题，不在此时确定具体算法：

```mermaid
flowchart TD
    D["信息库：代码、文档、决策记录、会话记忆"] --> R["信息表示：内容、来源、版本、关系"]
    T["任务描述 + 已有上下文"] --> K["候选召回"]
    R --> K
    K --> J["选择判断：适用性、支持程度、预期效用"]
    J --> S["集合选择：重复、互补、冲突、预算"]
    S --> P["上下文组装：片段、摘要、结构、引用"]
    P --> A["执行 Agent"]
```

图的文字版本：信息库 → 信息表示 → 候选召回 → 选择判断 → 集合选择 → 上下文组装 → 执行 Agent；任务描述与已有上下文参与候选召回。

权限和适用版本约束贯穿这些环节；已确认必须遵守的要求可以进入基础上下文。这里的“选择判断”仍保留多种候选解释。

这一框架还能给出几条明确、但尚待验证的理论预期：

- **匹配应允许有方向和条件。** 我们关心信息对任务的支持，不必要求它具有数学距离的对称性或三角不等式。
- **更多上下文不保证更好。** 重复、冲突和不适用内容意味着选择器应允许少选，甚至不增加可选信息。
- **单条信息的价值可能依赖其他信息。** 重复会产生收益递减；互补信息却可能组合后才有价值。因此，不能未经论证就假定整个问题满足次模性。
- **信息充分与执行成功需要分开解释。** 前者描述提供了什么依据，后者还取决于 Agent 能否使用这些依据。
- **初始上下文可以支持后续探索。** 它可以提供关键事实，也可以提供文件位置和关系线索。Anthropic 公开的混合方案就结合了预先加载的信息与运行时自主搜索。[R20 · 官方技术说明](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents)

对于代码修改、排错、方案设计和维护，这次检索支持我们先比较三种理论视角：**适用性、信息充分性、条件效用**。它们分别解释“这条信息是否适用于任务”“这些信息是否足以支持任务”“当前 Agent 使用后预计能获得多少收益”。下一步讨论度量时，可以先明确三者的关系，以及哪些属于准入条件、哪些属于预测信号、哪些属于最终评价目标。

## 五、讨论状态说明

截至本次导出，用户明确的是研究任务、优先服务的任务范围，以及先建立理论认识和框架、再讨论度量和开展测试的顺序。

以上六条技术路线、分层框架和理论预期属于助手根据资料提出的分析，尚未被确认为最终方案。尤其不将“关键需求覆盖”“条件效用”“知识图谱”或任何具体方法视为已选定的设计。

下列参考资料列出正文实际使用的来源；不将仅在搜索中出现、但未用于正文论述的材料混入清单。R12 是为 Sufficient Context 补充列明的原论文入口；R13 是原答复引用的官方介绍。

## 六、参考资料

### R01 — Anthropic Contextual Retrieval

- **标题：** Introducing Contextual Retrieval
- **来源与时间：** Anthropic，2024-09-19，官方技术文章。
- **链接：** [官方原文](https://www.anthropic.com/research/contextual-retrieval)
- **正文用途：** 为片段补充来源背景，结合向量检索与 BM25；说明信息表示对检索的影响。

### R02 — Cursor 语义搜索

- **标题：** Improving agent with semantic search
- **来源：** Cursor，官方技术文章。
- **链接：** [官方原文](https://cursor.com/blog/semsearch)
- **正文用途：** 编码 Agent 中语义检索与精确搜索的结合；效果属于厂商报告。

### R03 — Aider RepoMap

- **标题：** Repository map
- **来源：** Aider，官方项目文档。
- **链接：** [官方文档](https://aider.chat/docs/repomap.html)
- **正文用途：** 根据符号、文件依赖、会话状态与 Token 预算构造代码上下文。

### R04 — Microsoft GraphRAG

- **标题：** From Local to Global: A Graph RAG Approach to Query-Focused Summarization
- **来源与时间：** Darren Edge 等，2024；所查 arXiv 页面含 2025 年修订版。
- **链接：** [原论文](https://arxiv.org/abs/2404.16130)
- **正文用途：** 实体图、社区摘要与跨文档全局理解。

### R05 — Agent Retrieval Bench

- **标题：** Agent Retrieval Bench: Evaluating Repository Context Retrieval for Coding Agents
- **来源与时间：** Bowen Qin、Yi Xie，2026，arXiv 预印本。
- **链接：** [原论文](https://arxiv.org/abs/2607.24882)
- **正文用途：** 不同代码检索任务的关系需求；文件检索指标与最终修复质量的边界。

### R06 — Task-Aligned Retrieval（TAG）

- **标题：** Beyond Similarity: Task-Aligned Retrieval for Language Models
- **来源与时间：** Zhixing Sun、Shenghe Xu、Tao Li，2026，arXiv 预印本。
- **链接：** [论文页面](https://arxiv.org/abs/2605.27951)、[本次查阅的 v1 全文](https://arxiv.org/html/2605.27951v1)
- **正文用途：** 可追溯的条件—动作规则与适用性判断。

### R07 — REPLUG

- **标题：** REPLUG: Retrieval-Augmented Black-Box Language Models
- **来源与时间：** Weijia Shi 等，NAACL 2024；预印本最初发布于 2023 年。
- **链接：** [ACL Anthology 原论文](https://aclanthology.org/2024.naacl-long.463/)
- **正文用途：** 使用语言模型表现监督检索器，面向模型使用效果优化检索。

### R08 — Uplift-RAG

- **标题：** Uplift-RAG: Uplift-Driven Knowledge Preference Alignment for Retrieval-Augmented Generation
- **来源与时间：** Changle Qu 等，Findings of EMNLP 2025。
- **链接：** [论文页面](https://aclanthology.org/2025.findings-emnlp.511/)、[论文 PDF](https://aclanthology.org/2025.findings-emnlp.511.pdf)
- **正文用途：** 用有／无文档的质量差构造效用监督，训练在线重排器。

### R09 — Repoformer

- **标题：** Repoformer: Selective Retrieval for Repository-Level Code Completion
- **来源与时间：** Di Wu 等，ICML 2024，PMLR 235。
- **链接：** [正式论文页面](https://proceedings.mlr.press/v235/wu24a.html)
- **正文用途：** 仓库级代码补全中的选择性检索，允许不检索。

### R10 — 任务条件记忆效用

- **标题：** What Is This Memory Useful For? Measuring Task-Conditioned Utility in Long-Term Agent Memory
- **来源与时间：** Chih-Hsuan Yang 等，2026，arXiv 预印本。
- **链接：** [论文页面](https://arxiv.org/abs/2611.03930)、[本次查阅的 v1 全文](https://arxiv.org/html/2611.03930v1)
- **正文用途：** 任务条件下的配对效用测量，以及 SciCode、SWE-bench 子实验的结果与限制。

### R11 — Maximal Marginal Relevance（MMR）

- **标题：** The Use of MMR, Diversity-Based Reranking for Reordering Documents and Producing Summaries
- **来源与时间：** Jaime Carbonell、Jade Goldstein，SIGIR 1998。
- **链接：** [作者机构保存的原论文 PDF](https://www.cs.cmu.edu/~jgc/publication/The_Use_MMR_Diversity_Based_LTMIR_1998.pdf)
- **正文用途：** 在相关性与相对已选信息的新颖性之间进行权衡，减少重复。

### R12 — Sufficient Context 原论文

- **标题：** Sufficient Context: A New Lens on Retrieval Augmented Generation Systems
- **来源与时间：** Hailey Joren 等；2024 年发布预印本，ICLR 2025 工作。
- **链接：** [原论文](https://arxiv.org/abs/2411.06037)
- **正文用途：** 上下文充分性；区分证据不足与模型未能有效利用证据。

### R13 — Sufficient Context 官方介绍

- **标题：** Deeper insights into retrieval augmented generation: The role of sufficient context
- **来源与时间：** Cyrus Rashtchian、Da-Cheng Juan，Google Research，2025-05-14。
- **链接：** [官方介绍](https://research.google/blog/deeper-insights-into-retrieval-augmented-generation-the-role-of-sufficient-context/)
- **正文用途：** 对 R12 的研究动机、发现和应用作官方解释。

### R14 — 预算约束下的上下文证据保留

- **标题：** Recall Is Not Enough: A Reader-Context Diagnostic for Budget-Constrained Retrieval-Augmented Generation
- **来源与时间：** Ananto Nayan Bala，2026，arXiv 预印本；本次查阅页面为 v2。
- **链接：** [论文页面](https://arxiv.org/abs/2607.00725)、[v2 页面](https://arxiv.org/abs/2607.00725v2)
- **版本说明：** 搜索结果中也出现早期标题 What Survives Into Context: A Diagnostic for Budget-Constrained Multi-Hop RAG and When Submodular Evidence Packing Improves It；正文采用本次打开页面显示的修订后标题。
- **正文用途：** 检索集合与实际输入上下文的差别、证据保留与预算下的集合选择。

### R15 — 证据感知检索的下游效用

- **标题：** Assessing the Downstream Utility of Evidence-Aware Retrieval in RAG
- **来源与时间：** Utshab Kumar Ghosh、Debayan Mukhopadhyay、Shubham Chatterjee，2026，arXiv 预印本。
- **链接：** [原论文](https://arxiv.org/abs/2608.26379)
- **正文用途：** 更贴近答案证据的信号并不必然稳定预测或改善下游表现。

### R16 — Mem0

- **标题：** Mem0: Building Production-Ready AI Agents with Scalable Long-Term Memory
- **来源与时间：** Prateek Chhikara 等，2025，所查来源为 arXiv 论文。
- **链接：** [原论文](https://arxiv.org/abs/2504.19413)
- **正文用途：** 从会话中提取、整合、检索记忆；实验证据以长对话问答为主。

### R17 — Zep / Graphiti

- **标题：** Graphiti — Build Real-Time Knowledge Graphs for AI Agents
- **来源：** Zep，官方开源项目。
- **链接：** [官方 GitHub 仓库](https://github.com/getzep/graphiti)
- **正文用途：** 时态事实管理、来源追踪、增量更新，以及语义、关键词和图关系的混合检索。

### R18 — Just-in-Time Memory（JitMem）

- **标题：** Just-in-Time Memory: Learning to Curate Task-Adaptive Memory for LLM Agents
- **来源与时间：** 2026，arXiv 预印本。
- **链接：** [论文页面](https://arxiv.org/abs/2609.27334)、[本次查阅的 v1 全文](https://arxiv.org/html/2609.27334v1)
- **正文用途：** 保留原始轨迹，在新任务已知后进行任务定制的记忆整理；区分选择与呈现的贡献。

### R19 — Augment Context Engine MCP

- **标题：** Augment's Context Engine is now available for any AI coding agent
- **来源与时间：** Sylvain Giuliani，Augment Code；2026-02-06 发布，页面标注 2026-06-18 更新。
- **链接：** [官方说明](https://www.augmentcode.com/blog/context-engine-mcp-now-live)
- **正文用途：** 将上下文检索作为独立服务提供给不同执行 Agent 的产品实例。

### R20 — Anthropic Context Engineering

- **标题：** Effective context engineering for AI agents
- **来源与时间：** Anthropic，2025-09-29，官方技术文章。
- **链接：** [官方原文](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents)
- **正文用途：** 预先提供上下文与运行时自主搜索相结合；上下文作为持续管理对象。
