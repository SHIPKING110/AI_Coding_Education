# ADR-0034：暂不接入 Langfuse/LangSmith，自研观测台补强并预留导出缝

- 状态：已采纳
- 日期：2026-12-09
- 关联：ADR-0020（观测与指标口径）、ADR-0027（四指标 SLA）、ADR-0028（Agent 评测闸门）、`docs/plan/observability-hardening.md`

## 背景（Context）

项目已有完整的自研可观测与评测闭环：

- `AgentRunTrace` / `AgentRunSpan`（`backend/app/models/agent_trace.py`）：run/span 全链路，含 `parent_span_id`、模型、tokens、成本、时延，异步队列写入 + 采样 + 保留期清理（`backend/app/services/agent_ops.py`）；
- 检索专项 trace（`backend/app/services/rag_trace.py`）：分阶段耗时、命中分腿、门控原因；
- 评测闭环：精标评测集、LLM 裁判、人工复核 + Kappa/四指标 SLA、发版闸门（`scripts/deploy_gate.py`）、CI `eval-regression`；
- 后台观测台（ADR-0020）：RAG 五态、会话观测三级钻取、任务监控、PPT 页数对齐契约口径。

外部主流做法（LangSmith / Langfuse）解决的是通用 LLM 调试视图、prompt 管理与数据集实验台，与现有系统在**视图层**重叠，在**业务口径 / 发版闸门 / RBAC / 中文界面 / 离线可复现**上不可替代。

决策前核对的事实：

- Langfuse 当前为 **v4**，自托管需要 Web + Worker + Postgres + ClickHouse + Redis/Valkey + S3/Blob（官方 Self-Hosting 文档）；
- 本项目数据含未成年人 PII（家长手机号、学员姓名、反馈正文），按治理规则**只允许自托管**；单机 Windows + docker compose（db/backend/web）的运维预算与 v4 六件套不匹配；
- 现有评测台已有运行基线对比（整体/冻结集/逐条变化）与结果→trace 回链（`AgentEvalResult.trace_run_id`），真正缺的只有 prompt 指纹与视图打磨，而非平台能力。

## 决策（Decision）

1. **暂不接入** Langfuse / LangSmith；观测与评测的唯一真源保持在 PG 与仓库代码。
2. 按 `docs/plan/observability-hardening.md` 补强自研观测台与生产指标（可靠性/成本/在线质量/业务采纳/治理安全五组）。
3. **预留接入缝**：字段命名对齐 OTEL GenAI 语义，`trace_id = run_id`；维护导出脚本（NDJSON/OTLP 语义），未来接入 = exporter + LangChain CallbackHandler，**不重新埋点、不迁移评测**。
4. 如未来接入，只允许**自托管 + shadow 双写**；发版闸门、冻结集评测与 Kappa 校准永远留在仓库（可离线复现、可 code review、可 CI 回放）。
5. Cloud 形态不予考虑（PII 不出内网）。

## 理由（Rationale）

- **重叠的是视图，缺的是域口径**：Langfuse 不能定义“PPT 页数对齐”“RAG 五态”“组件协同”“冻结集回退 ≤2pp”这类业务/验收指标。
- **评测必须可复现**：把评测搬到外部平台会让 CI 闸门与发版流程依赖外部可用性，违背「离线可复现」的验收前提。
- **运维成本现实**：v4 自托管需要 ClickHouse/Redis/S3 常驻，单机单租户场景收益（更好的调试 UI）远小于成本。
- **叙事不靠平台**：冻结集 + 关键用例 + Kappa 校准 + 发版闸门 + CI 回归的对外表述强于“我们用了某平台”。

## 后果（Consequences）

- 正向：零新增服务与运维面；指标口径与闸门不分叉；导出缝让未来迁移成本固定为“写一个 exporter”。
- 代价：调试 UI 打磨需约 3 人日（P3）；放弃 Langfuse 现成的 trace 分享与告警生态（当前需求不成立，以阈值红点替代）。

## 重新评估的触发条件

1. 单日 run > 500 或引入第二机构/多租户；
2. 自研观测台 P1–P3 上线后，关键问题平均排障时长仍 > 30 分钟；
3. 需要给外部客户分享 trace 链接；
4. 出现复杂 LangGraph 多 Agent 链路，自研瀑布图无法表达。
