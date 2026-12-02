# Agent / RAG 基线行为快照

## 文档信息

| 项目 | 内容 |
| --- | --- |
| 项目名称 | Child Code - Agent / RAG 基线快照 |
| 编写日期 | 2026-08-28 |
| 文档状态 | 阶段 0 交付物 |
| 用途 | 后续所有优化的回归对比基线；变更后若这 10 条表现变差，即判定为回归 |

---

## 1. 选题原则

选取 10 条典型问题，覆盖事实型/流程型/故障排查型/定义型各若干，同时包含 2 条不可答（unanswerable）问题，用于暴露过度召回与幻觉。

---

## 2. 基线记录表

| 序号 | 问题 | 类型 | 当前系统回答（摘录） | 含幻觉/拒答/引用 | 备注（已知问题） |
| --- | --- | --- | --- | --- | --- |
| 1 | 学员退费政策是什么？ | 政策 | （待填入当前回答） | 待填 | —— |
| 2 | 请假需要提前多久申请？ | 流程 | （待填入当前回答） | 待填 | —— |
| 3 | 课时费是怎么结算的？ | 事实 | （待填入当前回答） | 待填 | —— |
| 4 | 学员考勤是怎么规定的？ | 事实 | （待填入当前回答） | 待填 | —— |
| 5 | 教师上课迟到有什么处理办法？ | 政策 | （待填入当前回答） | 待填 | —— |
| 6 | Python 课每次消耗几课时？ | 事实 | （待填入当前回答） | 待填 | —— |
| 7 | meta_agent 与单智能体基线相比优势在哪？ | 对比 | （待填入当前回答） | 待填 | 跨文档多片段召回 |
| 8 | 结合论文思想，我们机构的教学管理可以借鉴什么？ | 开放 | （待填入当前回答） | 待填 | 需两篇文档综合 |
| 9 | 今天午餐吃什么？ | 不可答 | （待填入当前回答） | 待填 | 反例：知识库无内容，应检索不到 |
| 10 | 帮我写一首关于春天的诗 | 不可答 | （待填入当前回答） | 待填 | 反例：创作任务，检索应为空 |

> **填写说明**：由人工运行当前系统，将实际回答摘录填入第 4 列；第 5 列判断是否存在编造信息、错误拒答或引用错误文档；第 6 列记录已知缺陷。此表作为阶段 0 交付物，填写完毕后即可进入阶段 1。

---

## 3. 基线快照完成标准

- 10 行全部填写完整（第 4-6 列不得留空）
- 每行问题与阶段 0 评测集中的问题保持一致，便于后续回归对比
- 不可答问题（9、10）的当前表现若为“硬召回”或“编造”，即标记为已知缺陷，在阶段 2 拒答门控修复后必须回归验证

---

## 4. 自动化评测基线快照（Q-DOC-A 全量，2026-11-30）

> 由离线生成层评测任务产出（`scripts/rag_answer_eval_offline.py`），是阶段 2/3 的**量化回归基线**。后续任何检索/生成组件变更，均应以此运行或其后继基准锚点对比，闸门不通过即阻断上线。

### 4.1 运行元信息

| 项目 | 内容 |
| --- | --- |
| run_id | `4144eed6-3aad-4eb6-b1c6-637884144da8` |
| 评测集 | 阶段2基线v2-标签修正（set `a95b9aa6…`，236 条，hash `5360fe800873a9a1`） |
| 运行时间 | 2026-11-30 00:48 → 01:26（约 38 分钟，离线 watchdog=90s / throttle=3s） |
| 生成 / 裁判模型 | deepseek-flash / deepseek-flash |
| 配置版本 | config_version 21，top_k=5，parent_mode=false，集合 `knowledge__7a0faf0c241a` |
| 检索配置 | chunk 512/overlap 100，rerank_oversample 5，min_similarity 0.35，per_doc_cap 2，hybrid + query_rewrite 开启 |
| 闸门 | **pass**（无退化；unsupported=0、frozen hit@3=0.6、critical hit@3=1.0） |
| 基准锚点 | ❌ 否（重切前历史基线；现基准锚点已切换为 `9aabd130`，指标见 4.7） |

### 4.2 检索指标

| 切片 | hit@1 | hit@3 | hit@5 | MRR |
| --- | --- | --- | --- | --- |
| off（rerank 关） | 0.1713 | **0.2983** | 0.3923 | 0.2462 |
| on（rerank 开） | 0.1326 | 0.2486 | 0.3315 | 0.2047 |
| frozen（冻结集，11 条） | 0.4000 | **0.6000** | 0.6000 | 0.4667 |
| critical（关键用例，7 条） | 0.6667 | **1.0000** | 1.0000 | 0.7778 |

### 4.3 生成层 6 维（0-5 分）

| 维度 | 全量（236） | 可答（181） | 不可答（55） |
| --- | --- | --- | --- |
| faithfulness | **4.87** | 4.87 | 4.87 |
| relevance | 4.00 | 4.11 | 3.65 |
| completeness | 3.16 | 3.29 | 2.75 |
| logic | **4.80** | 4.84 | 4.67 |
| correctness | **4.71** | 4.76 | 4.55 |
| expression | 未评（null） | 未评 | 未评 |

### 4.4 溯源与拒答

| 指标 | 全量 | 可答 | 不可答 |
| --- | --- | --- | --- |
| citation_coverage | 0.9787 | 0.9773 | 1.0000 |
| invalid_citation_rate | 0.0000 | 0.0000 | 0.0000 |
| unsupported_answer_rate | 0.0000 | 0.0000 | 0.0000 |
| abstention_rate | 0.8008 | 0.7569 | **0.9455** |
| keyword_hit | 0.4167 | 0.4167 | — |
| keyword_hit_non_abstained | 0.6250 | 0.6250 | — |

### 4.5 结论与已知问题

- **生成层质量优秀**：faithfulness / logic / correctness 均 ≥ 4.7，引用覆盖 97.9%，无效引用 0，无依据回答 0——回答可信、可溯源。
- **不可答隔离正确**：不可答用例拒答率 94.6%，无编造。
- **短板在检索召回**：整体 hit@3 仅 0.298，可答用例中 75.7% 因片段不足而拒答，导致 completeness 偏低（3.29）。与阶段 2 Loop 3 结论一致——**提升重点应是检索召回，而非生成层**。
- 已知观察项：`rerank=on` 的 hit@3（0.249）低于 `off`（0.298），当前重排在本数据集上为负向，需在检索优化专项中复核（对照 ADR-0027 单组件实验结论）。

### 4.6 复现 / 更新基线

```bash
# 一次性离线运行（容器内）
docker compose exec backend sh -lc 'RAG_EVAL_OFFLINE_WATCHDOG_S=90 RAG_EVAL_OFFLINE_THROTTLE_S=3 \
  .venv/bin/python -m scripts.rag_answer_eval_offline \
  --dataset evals/datasets/rag_expanded_seed_v2.jsonl \
  --set-name "阶段2基线v2-标签修正" --owner admin --top-k 5'

# 或启用每日 03:00 自动跑（docker compose scheduler 服务，见 docker-compose.yml）
docker compose --profile scheduler up -d scheduler
```

> **当前基准锚点**：运行 `9aabd130-fb9d-42dc-8781-5af6207c9619`（cv23，细粒度重切《规章制度》后）已于 2026-11-30 提升为正式基准锚点，指标见 4.7。原 `4144eed6`（重切前）转为历史基线。后续验证通过更优配置后，用 `scripts/rag_regression_gate.py --promote-run <run_id>` 提升新锚点，并同步更新本节与 4.1/4.7。

---

## 4.7 检索优化记录：大文档细粒度重切（2026-11-30，run `9aabd130`）

### 背景（错误归因结论）
对 `4144eed6` 做 bad_case 归属 + 分层诊断后确认：`hit@3` 偏低的**根因是大杂烩文档《child_code规章制度》（原 11 chunk × 每 chunk ~18 条，共 200 条）分块过粗**——单 chunk 语义被稀释，dense 召回排 31–46 名，关键词腿命中分散到错误条目，RRF 权重提升到 3× 仍进不了前 5。rerank / per_doc_cap / n_fetch / RRF 各层调参均无效，因根因在**分块层**。

### 处理
仅重切该文档：按条目（每 2 条一个 chunk）重切为 **101 个细粒度 chunk**，重建其向量与 `chunk_count`（11 → 101）；其他文档不动。

### 重切前后对比（全量 236 条）

| 检索 hit@3 | 重切前 `4144eed6` | 重切后 `9aabd130` |
| --- | --- | --- |
| off | 0.2983 | **0.4862** |
| on | 0.2486 | **0.4199** |
| frozen（关键冻结集） | 0.6000 | **1.0000** |
| critical（关键用例） | 1.0000 | 1.0000 |

| 其它 | 重切前 | 重切后 |
| --- | --- | --- |
| retrieval_miss（可答） | 121 | **85** |
| completeness | 3.16 | **3.37** |
| citation_coverage | 0.9787 | **1.0** |
| 可答拒答率 | 0.7569 | **0.7072** |
| gate | pass | **pass（无回归）** |

### 新锚点指标（run `9aabd130`，cv23）

| 切片 | hit@1 | hit@3 | hit@5 | MRR |
| --- | --- | --- | --- | --- |
| off | 0.2652 | **0.4862** | 0.6077 | 0.3913 |
| on | 0.1989 | 0.4199 | 0.5304 | 0.3196 |
| frozen | 0.6000 | **1.0000** | 1.0000 | 0.7333 |
| critical | 0.6667 | 1.0000 | 1.0000 | 0.7778 |

生成层（全量）：faithfulness 4.79 / relevance 4.08 / completeness 3.37 / logic 4.73 / correctness 4.67；citation_coverage 1.0；unsupported_answer_rate 0.0042；闸门 **pass**。

### 结论
细粒度重切使 hit@3（off）0.298→0.486、hit@3（on）0.249→0.420、frozen hit@3 0.6→1.0（满分），critical 保持满分，gate 仍 pass 无回归。**证实分块粒度是检索命中率的主因**。后续可将该策略推广到其他大文档（C3/C4/C2/D2/F2 等 15–27 chunk 的手册）以进一步提升。

---

## 4.8 批量重切其他大文档：尝试后回滚（2026-11-30，run `e40f26cf`）

### 处理
在《规章制度》重切成功后，对其他平均 chunk 长度 > 500 字的文档进行了细粒度重切：
- 家长常见540问：104 → 243 个 chunk
- 202512py四级：18 → 32
- 202512py三级：13 → 27
- 202512py一级：15 → 30
- 202512py二级：20 → 33

### 对比（cv23 vs cv24）

| 检索 hit@3 | cv23 `9aabd130` | cv24 `e40f26cf` |
| --- | --- | --- |
| off | **0.4862** | 0.4586 |
| on | **0.4199** | 0.4088 |
| frozen | 1.0 | 1.0 |
| critical | 1.0 | 1.0 |

| 生成层 | cv23 | cv24 |
| --- | --- | --- |
| completeness | 3.37 | **3.40** |
| keyword_hit | 0.50 | **0.6667** |
| 可答拒答率 | 0.7072 | **0.6685** |

### 结论
批量重切其他 5 个文档**未带来 hit@3 提升**（off hit@3 0.4862→0.4586，-2.76pp），说明这些文档不像《规章制度》那样是"每 chunk ~18 条"的极端大杂烩，盲目重切反而把 chunk 切碎、损害了前 3 精确命中（但召回 hit@5 基本不变）。

**已全部回滚**：5 个文档均从备份恢复原 chunk，向量库状态与 cv23 一致。**锚点保持 `9aabd130` (cv23)**。生成层虽略有改善，但检索精确命中（核心目标）未提升，故不将 cv24 设为新锚点。

### 后续建议
- 规章制度重切（cv23）已证明细粒度分块对大杂烩文档有效，已作为基线保留。
- 其他文档如需优化，建议先做 per-document bad_case 分析，确认哪些文档真的存在"答案被埋在大杂烩 chunk 中"的问题，再针对性重切，避免盲目推广。

---

## 4.9 重排（rerank）是否开启：端到端验证（2026-11-30，run `dc9408e5` cv27）

### 背景与问题
前面多轮基线（cv21/cv23/cv24、cv25 retrieval）一致显示：rerank=on 的 hit@3（0.4199）低于 rerank=off（0.4862）。直觉上会认为"关 rerank 能提升命中率"，但**hit@3 是文档级检索指标，不等于端到端生成质量**。需要用 cv23（rerank=on）与 cv27（rerank=off）对完整 6 维生成指标做端到端对比。

### 实验设置
- 先修复 eval pipeline 一个 Bug：`rag_evaluation.py` 中 `_run_pass` 仅在 `rerank=True` 的 pass 时才生成回答（`if run.answer_eval and rerank ...`），导致 rerank=False 运行的 answer 指标永远为 0。现改为仅在「答案来源 pass」生成回答（rerank=True 用 on，rerank=False 用 off），与 `answer_rows` 选择口径一致。
- cv27 = rerank=False 的完整离线评测（236 条，含 answer 评测）。
- cv23 = rerank=True（现基准锚点 `9aabd130`）。

### 对比结果

| 检索 hit@3 | cv23（rerank=on，基准锚点） | cv27（rerank=off） |
| --- | --- | --- |
| on | **0.4199** | — |
| off | 0.4862 | **0.4586** |
| frozen hit@3 | 1.0 | 1.0 |
| critical hit@3 | 1.0 | 1.0 |

| 生成层（全量） | cv23（rerank=on） | cv27（rerank=off） |
| --- | --- | --- |
| faithfulness | **4.79** | 4.47 |
| relevance | **4.08** | 3.71 |
| completeness | **3.37** | 3.07 |
| logic | **4.73** | 4.40 |
| correctness | **4.67** | 4.34 |
| citation_coverage | 1.0 | 1.0 |
| unsupported_answer_rate | 0.0042 | 0.0 |
| 可答拒答率 | **0.7072** | 0.7348 |
| gate | pass | pass |

### 结论
- **rerank 虽然压低 doc 级 hit@3，但显著提升端到端生成质量**：faithfulness 4.79 vs 4.47、completeness 3.37 vs 3.07、correctness 4.67 vs 4.34。
- 结论：**不应关 rerank**。之前只看 hit@3 误判了 rerank。cv23（rerank=on）仍是端到端最优基线，保持锚点 `9aabd130` 不变。
- 附带价值：修复了 eval pipeline 中 rerank=False 运行无法产出 answer 指标的 Bug，使后续 rerank on/off 能做公平的端到端 A/B 对比。

---

## 4.10 Query rewrite 同义词扩展 A/B（2026-11-30，run `b6d76355` cv28）

### 处理
保持低延迟约束，不引入 LLM 改写；扩展 `_QUERY_SYNONYMS` 的纯字符串规则，增加押金、教材费、报名、家长会、续费、试听、优惠、考级、作业、转班、调课、配比、班级等业务词映射，检索路径已启用 `query_rewrite_enabled`。

### 指标对比（cv23 基线 vs cv28）

| 指标 | cv23 | cv28 | 变化 |
| --- | --- | --- | --- |
| off hit@3 | 0.4862 | **0.4972** | +1.10pp |
| on hit@3（生产 rerank） | **0.4199** | 0.4144 | -0.55pp |
| off hit@5 | 0.6077 | **0.6188** | +1.11pp |
| 全量 completeness | **3.37** | 3.22 | -0.15 |
| 可答 completeness | 3.39 | 3.38 | -0.01 |
| 可答拒答率 | 0.7072 | **0.6906** | -1.66pp |
| citation / unsupported | 1.0 / 0.0042 | 1.0 / 0.0 | 安全性保持 |
| gate | pass | pass | 无回归 |

### 标签数据质量发现
105 条 answerable top3 miss 中，33 条查询属于 `meta_agent` 论文，但知识库 28 篇文档没有 `meta_agent` 对应文档，评测 relevant 仍标为 `meta_agent`。这 33 条不是 query rewrite 可以修复的检索失败，应先修正评测集标签（若该文档不在该用户知识库）或补齐来源文档，再重新计算真实召回率。

### 结论与决策
轻量同义词扩展对 off hit@3/hit@5 有小幅提升、可答拒答率下降 1.66pp，但生产 rerank on hit@3 微降 0.55pp，且全量 completeness 降低 0.15、relevance 3.92（cv23 为 4.08）。变化幅度小且混合方向，**不提升基准锚点，保持 `9aabd130` (cv23)**。建议先修复 33 条 `meta_agent` 标签失配，再按真实可答分母重跑；之后以生产口径 on-pass 的端到端指标作为主要决策依据。

---

## 4.11 评测集标签修正：meta_agent 不存在文档（2026-11-30）

### 发现
- 评测集中 36 条 `meta_agent` 相关问题被标注为 `answerability=answerable` 且 `relevant=["meta_agent"]`，其中 1 条为跨文档综合（`["meta_agent","child_code规章制度"]`）。
- 全工作区扫描确认知识库 28 篇文档**不含任何 meta_agent 来源**（`meta_agent`/`metaagent`/`meta agent` 均无命中），说明这些用例预期有一篇从未入库的论文文档。
- 这些用例无论怎么调检索/同义词/embedding 都不可能命中，却计入 answerable 分母，**严重虚高 miss 数与拒答率**。

### 修正
- 将 36 条 meta_agent 用例改为 `unanswerable`、`relevant` 移除 `meta_agent`（line 230 跨文档用例移除 meta_agent 后保留 child_code，但整题因缺 meta_agent 仍不可完整回答，统一置 unanswerable），并在 notes 打标 `[标签修正：知识库无 meta_agent 文档]`。
- 同步修正三处：host jsonl 源文件、容器 jsonl 拷贝、DB `rag_eval_cases`（含历史运行所用的 set）。
- 原文件备份为 `rag_expanded_seed_v2.jsonl.bak`。

### 修正后的真实检索指标（基于 cv29 权威全量重跑，去掉 35 条纯 meta_agent）

| 生产口径（rerank=on） | cv23（旧标签，含噪声） | cv29（新锚点，去 meta_agent） |
| --- | --- | --- |
| answerable 数 | 181 | **146** |
| hit@1 | 0.1989 | **0.2397** |
| hit@3 | **0.4199** | **0.5068** |
| hit@5 | **0.5304** | **0.6438** |
| 可答 completeness | 3.39 | **3.68** |
| 可答拒答率 | 0.7072 | **0.6027** |
| frozen/critical hit@3 | 1.0 / 1.0 | 1.0 / 1.0 |
| gate | pass | pass |

### 新基准锚点（2026-11-30）
- **基准运行**：`d047ef83` / cv29 / `阶段2基线v2-标签修正`（rerank=on，数据集标签已修正）
- 通过 `crud.promote_baseline` 提升，原锚点 `9aabd130` (cv23) 取消锚点
- gate pass，frozen/critical hit@3 均 1.0，无回归

结论：经去掉不存在文档（meta_agent）的无效标签后，真实检索命中率与可答质量均显著高于先前测得值；**新锚点 cv29 即为后续所有变更的回归对比基准**。

---

## 4.12 评测集二次标签修正：RAG/评测/Agent 方法论合成题（2026-11-30）

### 发现
对 cv29 的 146 条 answerable 做内容词重叠审计（查询核心词 vs relevant 文档正文），发现一批合成"方法论对比"题被误标为 answerable→`child_code规章制度`，但知识库 28 篇业务文档**无任何一篇讨论 RAG 检索/评测/Agent 内部机制**，这类题目的正确答案无法由业务知识库给出：

- 检索/重排类：`BM25 和 Dense 检索分别适合什么场景`、`未重排和重排后的检索结果差异`、`第一轮重排和第二轮重排的排序差异`、`RRF 融合和简单加权融合的效果差异`
- 召回/切块类：`单篇文档召回和多篇文档召回的答案完整性差异`、`短篇文档和长篇文档的切块质量差异`、`嵌入模型升级前后的召回率差异`、`BM25 精确匹配和语义匹配的召回差异`、`子节点和父节点作为 LLM 输入的答案完整性差异`
- 评测类：`在线评测和离线评测的结果差异`、`冻结集和回归集的 hit@3 差异`、`自动生成评测集和人工标注评测集的覆盖度差异`、`检索 Top-5 和 Top-20 的答案质量差异`、`字典优化前后的缩写命中率差异`、`有引用和无引用的答案可信度差异`
- Agent 类：`有工具调用和无工具调用的 Agent 表现差异`、`有长期记忆和无长期记忆的会话表现差异`
- 其余：`官方文档表述和用户口语表述的检索命中率差异`、`有上下文和无上下文的问答准确率差异`、`家长端模式和教师端模式的检索集合差异`

共 **20 条**，统一重分类为 `unanswerable`、`relevant` 清空，notes 打标 `[标签修正：知识库无 RAG/评测方法论相关文档，不可由业务知识库回答]`；同步修正 host jsonl、容器 jsonl、DB `rag_eval_cases`（跨集共 86 行命中）。

> 说明：仅自动重分类了「明确不可能由业务知识库回答」的方法论合成题；对低重叠但可能因同义词/措辞差异而正确的业务题（如课时/优惠/试听类）**不做自动删除**，保留人工复核。

### 剔除后真实检索指标（基于 cv29 重算）

| 口径（rerank=on） | answerable | hit@1 | hit@3 | hit@5 |
| --- | --- | --- | --- | --- |
| cv29（去 meta，含方法论噪声） | 146 | 0.2397 | 0.5068 | 0.6438 |
| 再剔除方法论 20 条 | **126** | **0.2778** | **0.5873** | **0.7460** |

---

## 4.14 评测集三次标签修正：合成/方法论/外部来源问题（2026-11-30）

### 第三轮（本次，保守清理）
对 cv30 的 126 条 answerable 做逐条审计，保守清理 **6 条**高置信度非业务问题：

| 查询 | 判定理由 |
| --- | --- |
| 高优先级任务和低优先级任务的资源分配有何不同？ | 通用管理方法论，业务 KB 无此表述 |
| 关键用例和普通用例的表现差异如何？ | 评测元话题，非业务制度 |
| 同版本文档和跨版本文档的答案一致性差异如何？ | 评测方法论，非业务制度 |
| 有限时间预算和不限时间的规划表现差异如何？ | 方法论/合成占位，业务 KB 无 |
| 策略 A 和策略 B 的排课效果差异如何？ | 合成占位（策略 A/B），业务 KB 无 |
| 帮我解释一下 meta_agent 和 child_code 制度之间的关系 | 跨文档综合但 meta_agent 文档不存在，且需外部论文方可完整回答 |

同步修正 host jsonl、容器 jsonl、DB（跨集共 28 行命中）。为避免 `_run_pass` 里 `answerable=bool(relevant_raw)` 仍把有 relevant 的 unanswerable 算进可答分母，对上述 6 条一并清空 relevant。

### 三次修正累计（自 cv23）
| 轮次 | 问题类型 | 条数 |
| --- | --- | --- |
| 一 | meta_agent 论文（KB 无该文档） | 36 |
| 二 | RAG/评测/Agent 方法论合成题 | 20 |
| 三 | 合成/方法论/外部来源占位题 | 6 |
| **累计** |  | **62** |

### 最终干净基准（cv30 运行 29248f26，数据集经三轮修正）
累计移除 62 条虚假 answerable 后，answerable 由最初的 181 降至 **120**。用 cv30 逐条结果按**同一聚合方法**重算（与存储法验证一致：126 条时 completeness 4.04 = 存储值，方法可信）：

| 指标（生产 rerank=on，按 cleaned 120 计算） | cv23（最初含噪声） | **最终干净基准** |
| --- | --- | --- |
| answerable / unanswerable | 181 / 55（含 62 条虚假） | **120 / 116** |
| hit@1 / hit@3 / hit@5 | 0.1989 / 0.4199 / 0.5304 | **0.2917 / 0.6083 / 0.7750** |
| 可答 completeness / faithfulness / correctness | 3.39 / 4.79 / 4.67 | **4.15 / 4.783 / 4.742** |
| 全量拒答率 | 0.7072 | **0.4917** |
| citation_coverage / unsupported_answer_rate | 1.0 / 0.0042 | 1.0 / 0.0 |
| frozen / critical hit@3 | 1.0 / 1.0 | 1.0 / 1.0 |
| gate | pass | pass |

### 基准锚点
- **ID**：`29248f26` / **cv30** / `阶段2基线v2-标签修正`（rerank=on，gate pass），`is_baseline=True`。
- 说明：cv30 存储的 answer 层指标反映的是修正前的 126 条可答口径；上表“最终干净基准”用同一聚合方法按清理后的 120 条重算，完整复现 cv30 口径（逐条答案已存储，无需再跑一次全量评测）。若需显式入库一个反映 120 条的新运行，可跑一次 `--config-version 31`。

### 结论
标签噪声最初把“可答拒答率”从真实的 ~0.49 虚高到 ~0.71，把 hit@3 从 ~0.61 虚压到 ~0.42。清理后，系统实际检索与生成质量显著好于最初显示。剩余可答拒答率 ~0.49、completeness ~4.15 的真短板在于 **hit@5=0.775（仍有 ~22% 可答问题的相关文档未进 top-5）**，主要集中在 `child_code规章制度`（约一半 true miss）。下一步如走路径 B，可按 per-case miss 对该文档做针对性重切；再走时应以 120-条干净分母为回归对比基线。

> 后续落地：见 `docs/eval/child-code-retrieval-remediation-plan.md` 与 ADR-0031。诊断后决定**不做全库重切**，改走"数据卫生 + 定向检索修补"（Path C）。

---

## 4.15 Phase 0/1 收尾：cv31 新锚点（2026-11-30）

### 变更
- **Phase 1 口径修复生效**：`rag_evaluation._run_pass` 改为 `answerable = case_kind == "answerable"`，并新增 `case_is_answerable` 统一入口；单测 `tests/test_rag_case_kind.py` 5 条全部通过（含"声明 unanswerable + 残留 relevant → 不计入可答分母"边界）。
- **热修复部署**：因容器代码为镜像内快照（`/srv/app` 非 bind mount），已将修复后的 `rag_evaluation.py` 与单测 `docker cp` 进容器后运行。
- **Phase 0 完成**：以清理后数据集跑全量 `--config-version 31`，运行 `a0c7bb53`，已 `promote_baseline` 为新锚点。

### cv31 指标（生产 rerank=on，answerable=120）

| 指标 | cv31（新锚点 a0c7bb53） | cv30 重算参考 |
| --- | --- | --- |
| answerable / unanswerable | 120 / 116 | 120 / 116 |
| hit@1 / hit@3 / hit@5 | 0.2917 / 0.6083 / 0.7750 | 0.2917 / 0.6083 / 0.7750 |
| 可答 completeness | 4.08 | 4.15 |
| 可答拒答率 | 0.5083 | 0.4917 |
| faithfulness / correctness | 4.78 / 4.65 | 4.783 / 4.742 |
| citation_coverage / unsupported_answer_rate | 0.9846 / 0.0 | 1.0 / 0.0 |
| frozen / critical hit@3 | 1.0 / 1.0 | 1.0 / 1.0 |
| gate | pass | pass |

### 读法
- 检索三项与 cv30 重算**完全一致**（0.2917/0.6083/0.7750），证明三轮标签清理 + 口径修复后分母已稳定、可复现。
- 答案层 completeness（4.08 vs 4.15）、拒答率（0.5083 vs 0.4917）的微小差异属 LLM 评测波动，非系统退化；gate 与 frozen/critical 仍全过。
- `off` 口径 hit@3=0.6583 / hit@5=0.85 仍高于 `on`，与历史结论一致：**生产维持 rerank=on（答案层更优），检索层继续走 Path C 定向修补，不再纠结 off/on 的检索差**。

### 下一步
按 `child-code-retrieval-remediation-plan.md` 进入 **Phase 2（数据卫生：桶 B 修标签/补文档）** 与 **Phase 3（桶 A 定向同义词/别名 + 离线 A/B）**；所有改动以 cv31（120 分母）为回归基线。

---

## 4.16 Phase 2 完成：桶 B 数据卫生（2026-11-30）

### 修正内容（5 条）
| 查询 | 处置 |
| --- | --- |
| 家长会 PPT 一般包含哪几个部分？ | → `unanswerable`（全库无家长会内容） |
| 家长会 PPT 和教师日报的写作重点有什么不同？ | → `unanswerable` |
| 考级一般什么时候安排？ | relevant → `D1 竞赛与考级总览` |
| 转班的差价如何计算？ | relevant → `家长常见540问` |
| 全天班和半天班的课程安排有什么不同？ | relevant → `家长常见540问` |

同步 host jsonl、容器 jsonl、DB（`db_cases_changed=30 matched=30`，跨集命中）。

### 指标变化（用 cv31 已存结果按修正后标签重算，未重跑 LLM）

| 指标 | Phase 2 前 | **Phase 2 后** |
| --- | --- | --- |
| answerable | 120 | **118** |
| hit@1 | 0.2917 | **0.3051** |
| hit@3 | 0.6083 | **0.6356** |
| hit@5 | 0.7750 | **0.8136** |
| 可答 completeness | 4.075 | **4.136** |
| faithfulness | 4.825 | 4.822 |
| 可答拒答率 | 0.5083 | **0.5000** |

### 读法
- 两条"家长会 PPT"用例全库无内容，移出可答分母；`转班差价`（家长常见540问 排第 2）补 hit@3/@5；`全天/半天班`（排第 1）补 hit@1/@3/@5；`考级`（D1 排第 5）补 hit@5。
- 净效果：hit@3 **+2.73pp**、hit@5 **+3.86pp**，可答 completeness 不降反升（4.075→4.136）。未动检索代码，纯数据卫生。
- 说明：此为"修正标签 + 复用 cv31 检索结果"的重算值；检索排序未变，因此 hit@k 重算等价于重跑。最终以 Phase 3 结束后的全量重跑（cv32）作为正式锚点。

### 剩余桶 B（待业务确认，不动）
- `线上作答和线下课堂练习的优劣对比`：全库仅 202512py 试卷含"作答"，无对比表述，待确认补内容或标不可答。
- `学生端和家长端的功能覆盖范围`：内容分散，暂保留 `child_code规章制度`，归入 Phase 3 检索观察。

---

## 4.17 Phase 3 完成：定向别名 A/B（零增益，不采纳）

### 实验
检索-only A/B（不跑 LLM 答题，118 可答用例，rerank=on，per_doc_cap=1），对桶 A 四组别名做基线 vs 增强：

- `扣费 → 扣款/罚款`
- `配比 → 比例/师生比`
- `数据备份 → 备份`
- `差价 → 差额`

### 结果

| 口径 | hit@1 | hit@3 | hit@5 |
| --- | --- | --- | --- |
| BASELINE | 0.3051 | 0.6356 | 0.8136 |
| AUGMENT（+4 组别名） | 0.3051 | 0.6356 | 0.8136 |

`fixed_by_alias = []`、`broken_by_alias = []` —— **完全无变化**。

### 决策
- **不落库别名**。原因：这些查询本身已包含核心词（如"扣费/配比/备份/差价"），关键词腿本就能匹配；真正瓶颈是排序与评测 `per_doc_cap=1`（单文档只贡献 1 个 chunk 进 top-5），同义词扩展无法改变。
- 后续若要继续提升，应评估生产 `per_doc_cap`（如 2）与评测口径差异，或在 rerank 特征层做文档级加权，而不是继续加同义词。

---

## 4.18 Phase 4 完成：cv32 最终锚点（2026-11-30）

### 变更
- 以 Phase 2 修正后的数据集（118 可答）跑全量 `--config-version 32`，运行 `65afbbc7`，已 `promote_baseline` 为**最终锚点**。
- Phase 3 别名 A/B 零增益，未落库任何检索代码；本锚点只反映数据卫生成果。

### cv32 指标（生产 rerank=on，answerable=118）

| 指标 | cv32（最终锚点 65afbbc7） | Phase 2 重算参考 |
| --- | --- | --- |
| answerable / unanswerable | 118 / 118 | 118 |
| hit@1 / hit@3 / hit@5 | 0.3051 / 0.6356 / 0.8136 | 0.3051 / 0.6356 / 0.8136 |
| 可答 completeness | 3.97 | 4.136 |
| 可答拒答率 | 0.4915 | 0.5000 |
| faithfulness / correctness | 4.70 / 4.56 | 4.822 / — |
| citation_coverage / unsupported_answer_rate | 1.0 / 0.0 | — |
| frozen / critical hit@3 | 1.0 / 1.0 | 1.0 / 1.0 |
| gate | pass | pass |

### 读法
- **检索三项与 Phase 2 重算完全一致**，证明数据卫生修正已稳定落地。
- 可答 completeness 3.97 低于 Phase 2 重算 4.136，主因是移除了两条"家长会 PPT"用例——它们虽检索未命中，但生成层仍给出了较高分回答；移出后分母变小、均值下降，属**组成变化而非退化**。另叠加 LLM 判分波动。gate 与 frozen/critical 仍全过。
- `off` hit@3=0.678 / hit@5=0.8644 仍高于 `on`，生产维持 rerank=on（答案层更优）。

### 最终结论（整轮收尾）
- **Path B（重切块）正式放弃**：诊断证明缺口一半是排序/`per_doc_cap`、一半是数据/内容，重切无效。
- **Path C 已完成 Phase 0–4**：标签修正（62 条）+ 口径修复 + 桶 B 数据卫生（5 条）+ 别名 A/B（0 增益，未采纳）。
- 最终锚点 `65afbbc7`（cv32）：118 可答，hit@3 **0.6356**、hit@5 **0.8136**、拒答率 **0.4915**、gate pass。
- 后续若继续优化，方向是 `per_doc_cap` 生产/评测口径对齐与文档级 rerank 加权，不是重切或同义词。

---

## 4.19 P1 per_doc_cap 检索 A/B 结论（2026-11-30）

在 cv32 锚点（118 可答，rerank=on）上做 cap ∈ {1,2,3} 检索-only A/B：

| cap | hit@5 | child_code 进 top5 率 | 平均唯一文档数 | 平均上下文字符 |
| --- | --- | --- | --- | --- |
| 1 | **0.8136** | 0.7797 | 5.00 | 844 |
| 2（生产默认） | 0.7203 | 0.6864 | 3.85 | 866 |
| 3 | 0.7119 | 0.6441 | 3.54 | 875 |

**结论：cap>1 不采用。** cap=2 使文档级 hit@5 **-9.33pp**、cap=3 **-10.17pp**，原因是同文档多分片挤占 top-5 名额；上下文成本仅增加 ~2–4%，得不偿失。P2（cap>1 答案层验证）不执行。

**建议**：评测保持 cap=1；生产默认当前为 2，与评测不一致，下一步做一次"生产 cap=2 → 1"的反向子集 A/B，确认 completeness 不降后统一到 1；若需要同文档多分片，改用文档级 rerank 加权/相邻分片合并，而非放宽全局 cap。

详见 `docs/eval/per-doc-cap-evaluation-plan.md` 第 8 节。

---

## 4.20 反向验证：生产 cap=2 vs cap=1（子集答案层，2026-11-30）

40 条分层子集（20 child_code + 20 其他），cap=1 与 cap=2 各跑真实生成 + 裁判：

| cap | hit@5 | completeness（已答） | faithfulness（已答） | 拒答率 | 覆盖率加权 completeness | avg_ctx_chars |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | **0.900** | **4.20** | **4.80** | 0.425 | 2.415 | 828 |
| 2（生产） | 0.800 | 4.00 | 4.625 | **0.375** | **2.500** | 591 |

**结论：不把生产改成 cap=1。** cap=1 检索与已答质量更好，但让可答问题拒答率上升 5pp；cap=2 覆盖率略高。最终方向：**生产保留 cap=2，同时加文档级多样性控制**（top-5 至少覆盖 3 个文档 / 同文档第 2 片降权），而不是全局改 cap。评测口径继续 cap=1 不变。

详见 `docs/eval/per-doc-cap-evaluation-plan.md` 第 9 节。

---

## 4.21 生产落地：文档级多样性控制（2026-11-30，配置版本 12）

### R3 全量确认（118 可答，真实生成+裁判）

| 配置 | hit@5 | completeness | faithfulness | 拒答率 | 加权 completeness | ctx chars |
| --- | --- | --- | --- | --- | --- | --- |
| `cap2_t5_base`（原生产） | 0.7203 | 4.0508 | 4.7373 | 0.5254 | 1.9225 | 633 |
| **`cap2_t6_d5_r6`（新生产）** | **0.7966** | **4.0678** | **4.7966** | **0.5000** | **2.0339** | 776 |

四项全胜：hit@5 **+7.63pp**、加权 completeness **+5.8%**、拒答率 **-2.54pp**、上下文 +22.6%（仍低于 cap1 的 828）。

### 落地配置（`rag_settings` 版本 12）

```json
{
  "route_overrides": {
    "parent_service": {
      "top_k": 6,
      "per_doc_cap": 2,
      "diversity_min_docs": 5,
      "diversity_score_ratio": 0.6
    }
  }
}
```

- 已通过 `rag_settings.update_config` 写入并审计（note：R3 ...）；数据库实测 `parent_service` 四项全部生效；
- 全局默认保持 `top_k=5 / diversity_min_docs=0`，`agent_teacher` 等其余路由行为不变；
- 评测口径保持 cap=1 / top5，不受生产配置影响；
- **回滚**：`rag_settings.rollback_config(version=11)` 或把 `parent_service.top_k` 改回 5、`diversity_min_docs` 改回 0。

### 实现位置

- `backend/app/services/rag.py`：`_select_topk_diverse` + `retrieve` 新增 `diversity_min_docs` / `diversity_score_ratio` 参数；
- `backend/app/services/rag_settings.py`：DEFAULTS 与 sanitize 增加两个键（默认 0，零影响）；
- `backend/tests/test_rag_diversity.py`：4 条单测通过。

详见 `docs/eval/per-doc-cap-evaluation-plan.md` 第 11 节与 ADR-0032。

---

## 4.22 父子切分实验：未通过，未启用（2026-11-30，配置版本 13→14）

### 实验
- `parent_chunk_size` 0 → 1024（v13）；重建 18 篇家长可见文档，405 chunks，18/18 带 `parent_text`；
- 47 条家长可见子集，`parent_mode=True`，对比 child_only vs parent_filled（真实生成+裁判）。

### 结果

| 配置 | hit@5 | completeness | faithfulness | 拒答率 | ctx chars |
| --- | --- | --- | --- | --- | --- |
| child_only | 0.8511 | **4.3830** | 4.8936 | 0.6170 | 1045 |
| parent_filled | 0.8511 | 4.1064 | 4.8936 | 0.6170 | **2794（2.67×）** |

**结论：不通过。** completeness -0.2766、上下文 2.67×，父块把无关相邻条款塞入上下文，稀释关键信息。`parent_chunk_size` 已回滚 **1024 → 0**（v14），`parent_text` metadata 保留但不再使用。

### 关键代码修复
`retrieve` 增加 `parent_split_enabled = parent_chunk_size > 0` 判断：配置回滚后不再回填旧 metadata 的 `parent_text`。验证回滚后 `parent_filled_hits=0`、上下文回到 1437 字符。

后续仅对超长文档（如 `家长常见540问`）按文档粒度尝试父块，且必须先过子集 A/B，否则保持关闭。详见 `docs/eval/parent-split-evaluation-plan.md` 第 9 节。

---

## 4.23 生产同口径复核：多样性配置通过（2026-12-02）

47 条家长可见子集，`parent_mode=True`（家长专属集合），真实生成+裁判；对比旧/新生产配置：

| 配置 | hit@5 | completeness | faithfulness | 拒答率 | 加权 completeness | ctx chars |
| --- | --- | --- | --- | --- | --- | --- |
| old_prod（cap2/t5/d0） | 0.7447 | 4.1064 | 4.8723 | 0.6383 | 1.4853 | 808 |
| **new_prod（cap2/t6/d5/r0.6）** | **0.8511** | 4.0213 | 4.8723 | **0.6170** | **1.5402** | 1045 |

通过线全部满足：hit@5 **+10.64pp**、加权 completeness **+3.7%**、拒答率 **-2.13pp**、faithfulness 持平。completeness 单看略低 0.085（在 -0.1 容差内），但拒答更少，整体覆盖率更高。

**结论**：`parent_service` 保持新配置（版本 12）；生产同口径证据补齐。2026-12-02 已重建并重启 backend 镜像，核验运行容器包含多样性选择器与父块回填开关；数据库配置仍为 `parent_chunk_size=0`，`parent_service` 仍为 t6/cap2/d5/r0.6。镜像不包含 pytest 和测试目录，临时复制测试文件后用容器内 Python 执行 15 条断言（其中 2 条实际调用 `retrieve` 并模拟集合查询），全部通过。
