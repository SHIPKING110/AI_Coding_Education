# 可观测性与 Agent 生产指标加固路线图（observability-hardening）

> 台账在 `.tasks/current.md`；本文件是计划与验收口径的稳定快照。
> 关联：ADR-0034（不接 Langfuse，自研观测台补强并预留导出缝）、ADR-0020（观测与指标口径）、ADR-0027（四指标 SLA）、ADR-0028（Agent 评测闸门）。

## 1. 背景与目标

项目已具备：run/span 全链路 trace（`agent_run_traces` / `agent_run_spans`）、检索专项 trace（`RagRetrievalTrace`）、评测集 + LLM 裁判 + 人工复核 + Kappa/四指标 SLA + 发版闸门（deploy_gate / CI eval-regression）。这套系统是**评测系统**，但**生产观测**还缺三类能力：

1. **排障体验**：有数据、缺视图（span 瀑布、错误分型、慢点定位）。
2. **实验对比**：评测运行已有基线 diff，但缺 prompt/配置指纹，改 prompt 前后无法归因。
3. **生产指标**：缺可靠性分型、成本效率、在线质量、业务采纳、治理安全五类“生产指标”，详见 §3。

目标：**不新增任何外部服务**，在现有 PG + FastAPI + Vue 底座上补齐上述能力，并预留 OTEL 语义导出缝，未来若接 Langfuse 只需写 exporter，不重新埋点。

## 2. 原则（先于代码）

- **指标字典先行**：每个指标必须写明 `定义 / 分子 / 分母 / 窗口 / 采样口径 / 展示位置 / 对应决策`；无法绑定决策或告警的指标不做。
- **唯一真源**：业务指标唯一真源是 PG 与仓库代码；评测口径永远可离线复现，不出仓。
- **命名对齐**：`trace_id = run_id`、span 命名向 OTEL GenAI 语义靠拢，为导出器铺路。
- **不阻塞主链路**：所有统计只读聚合或后台快照，观测写入失败不影响对话。
- **采样透明**：`AGENT_RUN_TRACE_SAMPLE_RATE < 1` 时，所有基于 run 表的指标页面必须显示采样率与保留期，避免“数字可信”的错觉。

## 3. 指标字典（新增部分，五组）

> 已有指标（成功/错误总数、RAG 五态与命中/漏检、PPT 对齐与交付、平均/P95 时延、按任务类型分段时延、交互 TTFT-P95、tokens、成本总额、意图/决策/任务分布、组件协同、评测侧工具召回/精确/序列/首工具/禁用/应拒答/事实覆盖/pass_rate）不重复列出。

### R 可靠性（数据已在 run/span，纯聚合）

| 编号 | 指标 | 定义（分母/分子） | 价值 |
| --- | --- | --- | --- |
| R1 | 错误分型率 | 按 `error_code` 分组 ÷ 窗口内 runs；top-N + 周环比 | 排障第一步，替代只看 error 总数 |
| R2 | 多次模型调用率 | `model_calls > 1` 的 run ÷ runs；同时展示 2/3/4+ 档位分布 | 规划多轮 vs 失控的区分 |
| R3 | 工具循环率 | 存在同一工具调用 ≥3 次的 run ÷ 有工具调用的 runs（阈值可配） | 捕捉规划器死循环 |
| R4 | 超时/限流/供应商错误率 | span.error 分类（timeout / rate_limit / 5xx）÷ 对应类型 span 数 | 区分“我们的 bug”与“上游的锅” |
| R5 | 工具健康度 | 按工具名：调用次数、错误率、P95、schema 校验失败率 | 工具漂移/改名早期预警 |
| R6 | 成本覆盖率 | `has_cost` 的 runs ÷ runs；cost 只用已计价事件（`llm_usage_events`） | 防止“成本为 0”的误读 |
| R7 | 成本/Token 效率 | `cost_per_success`、`tokens_per_success`（分母=ok runs）；输出/输入 token 比 | 涨成本时定位是量还是价 |
| R8 | 长任务队列等待 | 任务 `created_at → started_at` 的 P50/P95（PPT 任务契约表）；阶段耗时基线 | 依赖任务入队/开始时间埋点（当前契约表无 started_at），随 P2 补 |
| R9 | 采样透明度 | 页头展示当前采样率、保留天数、统计窗口 | 防指标误读（必须做，成本极低） |

### Q 在线质量（需抽样 judge 管道，周更非实时）

| 编号 | 指标 | 定义 | 备注 |
| --- | --- | --- | --- |
| Q1 | 生产无依据率 | 抽样 RAG 回答中“无依据”占比；口径复用 `rag_evaluation` 的判定 | 对标 ADR-0022 的 ≤5%，但生产侧只观测不阻断 |
| Q2 | 弃权正确性 | over-refusal（无需检索却拒答）与 under-refusal（应拒未拒）分开统计 | 用 needs_rag + 拒答判定交叉，无需新 judge 也能算出初版 |
| Q3 | 引用有效性率 | citation 指向的 chunk 真实存在且与回答相关的比例（抽样 judge） | 防“假引用” |
| Q4 | 重问率 / 澄清率 | 同会话内语义重复提问（embedding 相似度阈值）÷ 用户消息；澄清意图占比 | 重问率是“用户不满”的隐式代理 |
| Q5 | 放弃率 / 空答率 | 报错后会话无后续动作的会话占比；空白或截断回答（finish_reason=length）占比 | 长尾体验的真实伤口 |

### B 业务采纳（需要发布链路埋点，产品护城河）

| 编号 | 指标 | 定义 | 落点 |
| --- | --- | --- | --- |
| B1 | AI 草稿采纳率 | 生成过 `ai_draft` 的记录中，发布内容与草稿的字段级差异：完全采纳（0 改动）/ 轻改（<20% 字符）/ 重改 / 废弃 | feedback / evaluation / report 发布时计算并落审计 |
| B2 | 家长触达率 | 通知 24h/72h 已读率；反馈发布后打开率（若前端开埋点） | `notifications.read_at` |
| B3 | 家长客服解决率 | 会话无再问且未转人工的占比；转人工/投诉关键词触发率 | 家长客服域 |
| B4 | 使用渗透 | 周活教师数（WAU）、人均生成量、周环比 | run 表按 user_id 聚合 |

### G 治理与安全（评测闭环 + 合规红线）

| 编号 | 指标 | 定义 | 备注 |
| --- | --- | --- | --- |
| G1 | 评测覆盖度 | 按 agent/intent 的用例数；来自生产 trace 的用例占比（`source='trace'`） | 衡量评测集离真实流量多远 |
| G2 | Bad case 回流 | 每月新增 source=trace 用例数；run 发生 → 用例沉淀的中位天数 | 闭环速度指标 |
| G3 | 闸门历史 | 按周 AgentEvalRun gate（pass/fail/skip）比例；RAG Kappa 趋势 | 已有数据，缺视图 |
| G4 | 风险词触发率 | 家长消息命中风险词 ÷ 消息数；处置分布 | 复用 parent_service 风险词 |
| G5 | 越权与跨域违规 | 403 按路由分布；家长索引命中教师私有文档的次数（目标恒为 0） | 跨域用单测 + 抽样校验双保险 |

## 4. 存储与口径设计

- **即时聚合**：近 30 天窗口（与 trace 保留期 `AGENT_RUN_RETENTION_DAYS=30` 一致），实时从 PG 聚合，纯函数可单测。
- **每日快照表** `observability_daily`（新增迁移）：`date + scope(global/agent/intent) + metrics JSONB + sampled_rate + window`，保留 400 天。解决「trace 只保留 30 天 vs 趋势要看 90+ 天」的矛盾，也把「当时采样率」固化进历史，防止口径漂移后无法追溯。
- **成本口径**：分子只用 `llm_usage_events.cost`（已计价），分母用 `has_cost` 的 runs；同时输出覆盖率 R6，禁止把“未知成本”当 0。
- **质量抽样**：`agent_quality_samples`（或复用评测结果表 + `source='production'`），周抽样上限可配（默认 30 条），命中缓存不重复计费；先跑「无依据率 + 弃权正确性」两项，其余按需。
- **趋势一致性**：所有页面数字必须与 `/admin/agent-ops/stats` 同源函数，禁止各页各算。

## 5. 阶段计划（单人，按交付价值排序）

| 阶段 | 内容 | 工时 | 交付物 |
| --- | --- | --- | --- |
| P0 决策与口径 | ADR-0034、本文档评审；在 `.tasks/current.md` 登记 WS-OBS | 0.5d | 文档 |
| P1 可靠性聚合 | `app/services/observability.py`（纯函数）+ `/admin/agent-ops/stats` 扩展 R1–R7、R9；单测 `tests/test_agent_ops_stats.py` | 1.5d | 后端 + 测试 |
| P2 快照与趋势 | `observability_daily` 迁移；`scripts/observability_snapshot.py`；挂 scheduler profile；趋势 API | 1d | 迁移 + 脚本 + 接口 |
| P3 观测台 UI | span 瀑布图（A1）；P95/错误/P95-工具卡（A4）；趋势曲线；「trace→评测用例」按钮（A2）；评测运行 prompt 指纹（A3） | 2d | 前端 |
| P4 在线质量抽样 | `scripts/agent_quality_sample.py`（周更）+ Q1/Q2 首版（先算不花 token 的 over/under-refusal，再接 judge） | 1.5d | 脚本 + 指标 |
| P5 业务采纳埋点 | B1 发布时草稿 diff + 落审计；B2 通知已读率；B4 WAU | 1d | 后端聚合 + 卡片 |
| P6 治理与安全 | G1–G3 视图（覆盖度/回流/闸门趋势）；G4 风险词率；G5 403 面板 | 0.5d | 后端 + 卡片 |
| P7 导出缝与收尾 | `scripts/export_traces.py`（OTEL GenAI 语义 NDJSON）；文档与 CONTINUITY 更新 | 0.5d | 脚本 + 文档 |

合计约 **8.5 人日**。P1–P3 优先（排障与实验价值立竿见影）；P4–P6 可等数据量触发（建议阈值：单日 run > 100 或出现一次“用户明显不满但仪表盘全绿”的事故）。

## 6. 验收标准

- 每个新指标：一个纯函数单测 + 一处 UI 展示 + 文档中一行口径（分母/窗口/采样）。
- 快照任务可重放：同一窗口重复执行结果一致（幂等 upsert 以 date+scope 唯一）。
- 采样率 <1 时，指标页展示采样率和保留期，R6 成本覆盖率可见。
- 前后端质检：`uv run ruff check .`、`uv run pytest`（含新增用例）、`npm run build` 全绿。
- 页面数字与 `/admin/agent-ops/stats` 同源一致（抽样比对）。
- 迁移进 CI 空库重放（现有 ci.yml 已覆盖）。

## 7. 风险与对策

| 风险 | 对策 |
| --- | --- |
| 采样偏差让指标失真 | R9 采样透明度 + 快照固化当周采样率；验收类结论只用评测（全量集） |
| judge 抽样花钱 | 周抽样 + 上限 + 内容哈希缓存；先做零成本的 over/under-refusal |
| 指标膨胀 | 字典评审：每个指标必须绑定一个决策或告警，否则不进面板 |
| 30 天 trace 保留 vs 90+ 天趋势 | `observability_daily` 快照（400 天） |
| 双真源 | 分母/分子定义集中在 `observability.py`，页面只消费同一函数 |
| 实时告警平台化冲动 | 本期只做阈值红点（错误率/无依据率/成本突增），不做告警服务 |

## 8. 明确不做

- 不接 Langfuse/LangSmith（ADR-0034）；未来接入只做 shadow 双写 + exporter。
- 不做实时流式追踪（Kafka/collector）；单机业务量用 PG 聚合足够。
- 不做无决策绑定的“好看指标”（如无上下文的点赞式图表）。

## 9. 重新评估接 Langfuse 的触发条件（与 ADR-0034 一致）

1. 单日 run > 500 或引入第二机构/多租户；
2. P1–P3 上线后，关键问题平均排障时长仍 > 30 分钟；
3. 需要对外分享 trace 链接；
4. 复杂 LangGraph 链路自研视图无法表达。
