# ADR-0032：生产检索启用顶层多样性控制（top_k=6 + per_doc_cap=2 + diversity floor）

## 状态

已采纳（2026-11-30，配置版本 12）

## 背景

P1 检索-only A/B 发现：生产 `per_doc_cap=2` / top5 让同文档多个分片挤占 top-5，文档级 hit@5 从 0.8136（cap=1）跌到 0.7203（-9.33pp）；反向子集答案层发现：cap=1 虽检索更好，但让可答问题拒答率上升 5pp。既不能盲目恢复 cap=1，也不能容忍当前 top-5 只有平均 3.85 个不同文档。

## 决策

**仅对生产 `parent_service` 路由启用多样性控制**，其余路由与评测口径不变：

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

- top-5 位置由 5 个不同文档占满（强制文档多样性），第 6 个槽预留给同文档第 2 片分片（保留 cap=2 的覆盖率）；
- `diversity_score_ratio=0.6`：第一遍只选分数 ≥ 最高分 60% 的文档，避免为凑文档数硬塞弱相关结果；
- 默认 `diversity_min_docs=0`，对其他路由及评测口径零影响；
- 配置走 `rag_settings.update_config` 版本化 + 审计，版本 12，可一键回滚到版本 11。

## 验收（R3 全量 118，真实生成+裁判）

| 指标 | 生产前 cap2/t5 | 生产后 cap2/t6+d5/r6 | 变化 |
| --- | --- | --- | --- |
| hit@5 | 0.7203 | 0.7966 | +7.63pp |
| completeness | 4.0508 | 4.0678 | +0.0170 |
| faithfulness | 4.7373 | 4.7966 | +0.0593 |
| 拒答率 | 0.5254 | 0.5000 | -2.54pp |
| 加权 completeness | 1.9225 | 2.0339 | +5.8% |
| 平均上下文字符 | 633 | 776 | +22.6% |
| 错误数 | 0 | 0 | — |

结论：新配置比原生产 cap2/t5 全面占优，且上下文消耗仍低于 cap=1 参考值（828 字符）。

## 生产同口径复核（parent_mode=True，47 条家长可见子集）

| 配置 | hit@5 | completeness | faithfulness | 拒答率 | 加权 completeness | ctx chars |
| --- | --- | --- | --- | --- | --- | --- |
| old_prod（cap2/t5/d0） | 0.7447 | 4.1064 | 4.8723 | 0.6383 | 1.4853 | 808 |
| **new_prod（cap2/t6/d5/r0.6）** | **0.8511** | 4.0213 | 4.8723 | **0.6170** | **1.5402** | 1045 |

生产同口径证据与原 R3（parent_mode=False 系统集合）方向一致：hit@5 +10.64pp、加权 completeness +3.7%、拒答率 -2.13pp，通过全部放行标准。`parent_service` 保持新配置。

## 不做的事

- 不改评测口径（cap=1 / top5 保持不变，跨版本可比）；
- 不改全局生产 default（top_k=5 / diversity_min_docs=0）；
- 不把 `per_doc_cap` 改成 1（反向验证会拒答率上升）；
- 不把 top_k 全局改成 6（只对 `parent_service` 路由启用，先灰度验证）。

## 风险与回滚

- 风险：`score_ratio` 阈值可能把弱相关文档排出 top-5 → 由 R1b/R2/R3 平均 5 文档、hit@5 0.7966 验证可接受；
- 回滚：`rag_settings.rollback_config(version=11)` 或把 `parent_service.top_k` 改回 5、`diversity_min_docs` 改回 0。

## 参考

- `docs/eval/per-doc-cap-evaluation-plan.md`（P1/R1/R1b/R2/R3 完整对比）
- `docs/eval/document-diversity-selection-design.md`
- `backend/app/services/rag.py` `_select_topk_diverse`
- `backend/app/services/rag_settings.py`
- `backend/tests/test_rag_diversity.py`
