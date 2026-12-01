# ADR-0031：child_code 召回缺口修补策略（放弃重切块，转针对性修复）

## 状态

已采纳（2026-11-30）。**Phase 0/1 已完成**：评测口径修复 + 单测 5 条通过。**Phase 2 已完成**：5 条桶 B 数据卫生修正后，可答分母 120→118，hit@3 0.6083→0.6356、hit@5 0.7750→0.8136（重算）。**Phase 3 已完成**：四组定向别名检索-only A/B 零增益、零损坏，按规则**不落库**；瓶颈确认为排序/`per_doc_cap`，非同义词。**Phase 4 已完成**：cv32（`65afbbc7`）全量跑完并提升为最终锚点——118 可答，hit@3 **0.6356**、hit@5 **0.8136**、拒答率 **0.4915**、gate pass、frozen/critical 1.0。**结论：Path B 重切块正式放弃**；后续方向为 `per_doc_cap` 生产/评测口径对齐与文档级 rerank 加权。

## 背景

评测集「阶段2基线v2-标签修正」经三轮标签修正后（meta_agent 36 + 方法论 20 + 合成题 6 = 62 条虚假 answerable 清理），建立干净锚点 cv30（`29248f26`）：可答 120 条，hit@3 = 0.6083，hit@5 = 0.7750，可答 completeness 4.15，可答拒答率 0.4917，gate pass。

剩余主缺口为 `child_code规章制度` 的真 miss@5。原候选方案 Path B = 重切该文档 + 重建索引 + 重跑全量评测。逐条诊断后需决定是否执行。

## 决策

**不执行 Path B（重切块），改走 Path C（数据卫生 + 定向检索修补）。**

诊断依据（15 条 true miss@5，排除已清理 6 条）：

- **桶 A（约 8 条）内容已在库内但未检出**：报名材料、数据备份、师生配比、迟到扣费、端侧界面、月/季报、年/季总结、提前看期末评估。核心词在文档正文命中率高（多为 60–100%），属排序/语义/同义词问题。
- **桶 B（约 7 条）内容缺失或相关文档标错**：家长会 PPT（全库无内容）、转班差价（只在家长常见540问）、考级（更似属 D1 竞赛与考级总览）、线上作答（只在 202512py 系列）、全天/半天班（不在 child_code）、学生端/家长端功能（内容分散）。

重切块既不能解决桶 A 的排序/语义问题（反而可能切碎语义），也不能解决桶 B 的数据/内容问题，故不是正确杠杆。

Path C 组成：

1. **C1 数据卫生**：修正桶 B 的错误 `relevant`；全库无内容的补文档或标 `unanswerable`。
2. **C2 定向同义词/别名**：仅对桶 A 高频别名做关键词腿映射（扣费↔扣款、差价↔差额、配比↔比例、备份等），逐条加、离线 A/B、开关化，不扩全量。
3. **C3 参数评估**：评估生产 `per_doc_cap` 与评测 `per_doc_cap=1` 的口径差异，不直接改评测口径；rerank 保持 on。
4. **C4 回归**：以 120 分母为基线，跑 `--config-version 31` 入库新锚点，消除"存储指标 vs 重算指标"分叉。

同时修复评测口径 bug：`_run_pass` 的 `answerable = bool(relevant_raw)` 未尊重 `case.answerability`，本轮曾靠手工清空 relevant 规避；应统一到 `_case_kind` 判定。

详见 `docs/eval/child-code-retrieval-remediation-plan.md`。

## 验收红线

可答 hit@3 ≥ 0.6083；hit@5 净提升 ≥ +1pp；completeness ≥ 4.15；拒答率 ≤ 0.4917；frozen/critical hit@3 = 1.0；deploy_gate pass。

## 不做的事

- 不重切全库、不换 embedding 模型、不改 chunk 策略。
- 不直接改评测 `per_doc_cap` 口径。
- 不为桶 B 强行造检索修补。

## 风险

- 同义词扩过头伤 hit@3 → 逐条加 + A/B + 开关化。
- 业务方无法确认桶 B 补文档 → 先标 `unanswerable` 待补。
- LLM 评测波动 → 固定锚点对比，必要时跑两次取中位。

## 何时重启 Path B

仅当 Phase 2/3 后 `child_code规章制度` 仍有 ≥5 条 true miss，且确认"有答案但 top-5 检不出"，且已排除同义词/别名/标签/内容因素，且单文档受控实验证明重切能让其真 miss@5 降 ≥50% 且全局红线不回退。

## 参考

- `docs/eval/child-code-retrieval-remediation-plan.md`
- `docs/eval/baseline-snapshot.md` 第 4.11–4.14 节
- `backend/app/services/rag_evaluation.py`（`_run_pass` / `_case_kind`）
- `backend/scripts/rag_answer_eval_offline.py`
- ADR-0023（保 hybrid）、ADR-0027（校准 SLA 与检索观测）、ADR-0028（评测闸门）
