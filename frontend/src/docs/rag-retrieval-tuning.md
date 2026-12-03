# RAG 检索调优与生产基线

> 适用页面：后台管理 → 评测（`/rag/eval`）、链路（`/rag/traces`）、检索设置。本文记录 2026-11 轮检索优化（数据卫生、口径修复、文档级多样性控制、父子切分实验）的结论、生产配置与回滚方式，作为后续调参的基线。

## 一、结论先行

| 项目 | 决策 | 生产状态 |
| --- | --- | --- |
| 重切块（Path B） | 放弃 | 未启用 |
| 数据卫生 + 评测口径修复（Path C） | 采纳 | 已落地 |
| 文档级多样性控制 | 采纳 | `parent_service` 路由已启用 |
| 父子文档切分 | 否决 | `parent_chunk_size=0` |

## 二、生产配置（版本 12）

仅作用于 `parent_service` 路由，其他路由与全局默认不变：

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

- `top_k=6`：5 个不同文档占满 top-5，第 6 个槽预留给同文档第 2 片；
- `per_doc_cap=2`：保留覆盖率，避免单文档霸榜；
- `diversity_min_docs=5`：强制 top-5 文档多样性；
- `diversity_score_ratio=0.6`：只从最高分 60% 以上的文档中选，避免硬凑弱相关结果；
- 全局默认仍为 `top_k=5 / diversity_min_docs=0`，其他路由零影响。

## 三、关键证据

### 1. 全量 118 可答（系统集合口径）

| 配置 | hit@5 | completeness | faithfulness | 拒答率 | 加权 completeness | ctx chars |
| --- | --- | --- | --- | --- | --- | --- |
| cap2/t5（原生产） | 0.7203 | 4.0508 | 4.7373 | 0.5254 | 1.9225 | 633 |
| **cap2/t6/d5/r0.6** | **0.7966** | **4.0678** | **4.7966** | **0.5000** | **2.0339** | 776 |

### 2. 生产同口径 47 条家长可见子集（`parent_mode=True`）

| 配置 | hit@5 | completeness | faithfulness | 拒答率 | 加权 completeness | ctx chars |
| --- | --- | --- | --- | --- | --- | --- |
| old_prod（cap2/t5/d0） | 0.7447 | 4.1064 | 4.8723 | 0.6383 | 1.4853 | 808 |
| **new_prod（cap2/t6/d5/r0.6）** | **0.8511** | 4.0213 | 4.8723 | **0.6170** | **1.5402** | 1045 |

生产同口径下 hit@5 **+10.64pp**、加权 completeness **+3.7%**、拒答率 **-2.13pp**，通过放行标准。

### 3. 父子切分实验（已否决）

`parent_chunk_size=1024` 在 47 条子集上使 completeness 从 4.3830 降到 4.1064、上下文膨胀到 2.67×，因此回滚为 0。检索层新增开关：`parent_chunk_size=0` 时不再回填历史 `parent_text` metadata。

## 四、调参顺序（建议）

1. **先修数据与口径**：`answerability`、`relevant`、标签修正优先于调参；
2. **再看检索层**：hit@3/hit@5、`avg_uniq_docs`、`avg_ctx_chars`；
3. **最后看答案层**：completeness / faithfulness / 拒答率 / 加权 completeness；
4. 任何配置变更先跑 40–50 条分层子集，通过后再跑全量；
5. 生产变更必须走 `rag_settings.update_config` 版本化 + 审计，保留回滚版本。

## 五、回滚

```python
from app.services import rag_settings
# 回滚到版本 11（多样性配置之前）
rag_settings.rollback_config(db, version=11)
```

或只改 `parent_service`：

```json
{"top_k": 5, "diversity_min_docs": 0, "diversity_score_ratio": 0.0}
```

## 六、相关文档

- `docs/eval/baseline-snapshot.md`：4.15–4.23 完整锚点与 A/B 记录
- `docs/eval/per-doc-cap-evaluation-plan.md`：per-doc cap 与多样性控制实验
- `docs/eval/parent-split-evaluation-plan.md`：父子切分实验与否决结论
- `docs/adr/adr-0032-production-diversity-control.md`：生产多样性控制决策
- `docs/adr/adr-0033-parent-split-rejected.md`：父子切分否决决策
