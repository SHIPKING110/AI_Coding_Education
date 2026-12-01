# 文档级多样性控制（diversity floor）设计

> 背景：P1 证明 cap=2 使文档级 hit@5 -9.33pp；反向子集证明 cap=2 的答案覆盖率略优（拒答率低 5pp）。
> 目标：在**保留 cap=2 覆盖率**的同时，恢复 cap=1 的文档多样性，避免同文档 2 个分片挤占 top-5。
> 状态：设计草案（未实现、未上线）。

## 1. 问题

当前生产 `per_doc_cap=2`，top-5 可能出现同一文档 2 个分片，导致：

- 平均唯一文档数 5.00（cap=1）→ 3.85（cap=2）；
- `child_code规章制度` 进 top-5 率 0.78 → 0.69（P1，118 用例）；
- 文档级 hit@5 0.8136 → 0.7203。

但 cap=1 又会让可答问题拒答率上升 5pp（子集 A/B），不能直接切回。

## 2. 方案：多样性下限（diversity floor）

在**最终排序之后、per_doc_cap/top_k 截断之前**，做两阶段选择：

1. **第一遍（保多样性）**：按有效分从高到低扫描候选，每个文档只取 1 个分片，直到选满 `diversity_min_docs` 个不同文档（默认 0=关闭；建议 3）。
2. **第二遍（保覆盖率）**：对剩余空位，按现有 `per_doc_cap` 规则继续填充，允许同文档第 2 个分片。

这样：

- top-5 至少覆盖 `min(diversity_min_docs, top_k)` 个不同文档；
- 剩余名额仍可给同文档第 2 片，保留 cap=2 的上下文收益；
- `diversity_min_docs=0` 时行为与现状完全一致（默认关闭，零风险）。

### 伪代码

```text
def select_topk(cands, top_k, per_doc_cap, diversity_min_docs):
    out, per_doc, seen_docs = [], {}, set()
    # pass 1: one chunk per doc
    for c in cands:
        if len(seen_docs) >= diversity_min_docs: break
        if c.doc_id in seen_docs: continue
        out.append(c); seen_docs.add(c.doc_id); per_doc[c.doc_id] = 1
        if len(out) >= top_k: return out
    # pass 2: existing cap logic
    for c in cands:
        if c in out: continue
        if per_doc.get(c.doc_id, 0) >= per_doc_cap: continue
        out.append(c); per_doc[c.doc_id] = per_doc.get(c.doc_id, 0) + 1
        if len(out) >= top_k: break
    return out
```

### 防"弱相关文档被硬塞"

第一遍只应在**分数不离谱**时生效：可加阈值 `diversity_score_ratio`（如 0.6）：

- 仅当候选分 ≥ 当前已选最高分 × `diversity_score_ratio` 时，才允许为凑文档数选入；
- 否则跳过，交给第二遍正常填充。

默认 `diversity_score_ratio=0.0`（不限制）用于 A/B；上线建议 0.5–0.6。

## 3. 配置与开关

- 新增配置键（rag config / overrides）：
  - `diversity_min_docs`：int，默认 `0`（关闭）。
  - `diversity_score_ratio`：float，默认 `0.0`。
- 读取位置：`rag.retrieve` 中与 `top_k`/`per_doc_cap` 同处（约 line 1613–1616）。
- 评测保持 `per_doc_cap=1`，不设置 diversity（cap=1 已天然多样）。

## 4. A/B 验证计划

### R1 检索-only（118 用例，无 LLM）
对比：
- baseline：cap=2, diversity=0
- 实验：cap=2, diversity_min_docs ∈ {3, 4}, ratio ∈ {0.0, 0.6}

指标：
- 文档级 hit@1/3/5
- 平均唯一文档数、child_code 进 top5 率
- avg_ctx_chars

通过线：hit@5 相对 baseline 提升 ≥ +5pp，且 avg_ctx_chars 增幅 ≤ 10%。

### R2 答案层（40 条子集，真实生成+裁判）
对比 baseline cap=2 vs 最优多样性配置：
- completeness / faithfulness
- 拒答率（关键：不能比 baseline 高 >2pp）
- 覆盖率加权 completeness

通过线：
- hit@5 提升 ≥ +5pp
- 覆盖率加权 completeness 不低于 baseline
- 拒答率不升 >2pp
- gate pass

## 5. 风险

| 风险 | 对策 |
| --- | --- |
| 硬塞弱相关文档 | `diversity_score_ratio` 阈值 |
| 多样性挤掉同文档关键第 2 片 | 只保证前 N 个文档，剩余仍按 cap=2 填 |
| 配置误开影响生产 | 默认 0；灰度开关；可一键回滚 |
| 与多意图路径行为不一致 | 先在单查询主路径实现，多意图路径后续同步 |

## 6. 实施点

- `backend/app/services/rag.py`
  - 抽 `_select_topk_diverse(cands, top_k, per_doc_cap, min_docs, score_ratio)`。
  - 在 line ~1840 的截断处替换为调用该函数（默认参数保持现状）。
  - `retrieve` 读取 `diversity_min_docs` / `diversity_score_ratio`。
- 单测：`backend/tests/test_rag_diversity.py`
  - min_docs=0 时与旧逻辑逐条一致
  - min_docs=3 时 top-5 至少 3 个文档
  - ratio 阈值阻止弱相关文档被塞入
- 文档：本设计 + 结果写入 `baseline-snapshot.md`。

## 7. 与既有结论的关系

- 不改变评测口径（cap=1）。
- 不改变生产 cap=2。
- 只新增"选择策略"，同时拿多样性与覆盖率；若 A/B 失败，默认关闭、零影响。
