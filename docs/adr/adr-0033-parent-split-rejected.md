# ADR-0033：父子文档切分实验未通过，不启用

## 状态

已否决（2026-11-30，实验完成；配置版本 13→14 回滚）

## 背景

`child_code规章制度` 等长条款文档在 512 字子块下可能出现"命中但上下文不完整"。代码早已支持父子切分（`_build_parent_texts` + `parent_text` metadata 回填），但 `parent_chunk_size=0` 未启用。本实验验证开启 `parent_chunk_size=1024` 是否能提升答案完整性。

## 实验与结果

- 18 篇家长可见文档重建，405 chunks，18/18 带 `parent_text`；
- 47 条家长可见子集，`parent_mode=True`，对比 child_only vs parent_filled（deepseek-flash 生成+裁判）：

| 配置 | hit@5 | completeness | faithfulness | 拒答率 | ctx chars |
| --- | --- | --- | --- | --- | --- |
| child_only | 0.8511 | **4.3830** | 4.8936 | 0.6170 | 1045 |
| parent_filled | 0.8511 | 4.1064 | 4.8936 | 0.6170 | 2794（2.67×） |

- completeness **-0.2766**（要求 ≥ +0.15），上下文 **2.67×**（超单条 2048 上限），hit@k/faithfulness/拒答率持平。

## 决策

- **不启用父子切分**：`parent_chunk_size` 回滚 1024 → 0（配置版本 14）。
- 保留已写入的 `parent_text` metadata（不再使用，避免重建成本）。
- 根因：512 子块已能覆盖主要条款；1024 父块把无关相邻条款一并塞入，稀释了关键信息。只有 `家长常见540问` 这类超长文档才可能受益。

## 关键修复：回填必须受配置开关控制

原 `retrieve` 只要 metadata 有 `parent_text` 就回填，导致"配置回滚但旧父块仍生效"的隐性行为。已增加：

```python
parent_split_enabled = int(cfg.get("parent_chunk_size", 0) or 0) > 0
```

`parent_chunk_size=0` 时不再收集/回填 `parent_text`。回滚后验证：47 条子集 `parent_filled_hits=0`，上下文 1437 字符。

## 后续（不做默认）

- 仅对超长文档按文档粒度启用父块；
- 或只回填"命中子块前后各 1 块"（约 768–1024 字符）；
- 任何启用前必须先过子集答案层 A/B（completeness ≥ +0.15，上下文 ≤ 2048/条），否则保持 0。

## 参考

- `docs/eval/parent-split-evaluation-plan.md` 第 9 节
- `docs/eval/baseline-snapshot.md` 4.22
- `backend/app/services/rag.py` `_build_parent_texts` / `parent_split_enabled`
- `backend/app/services/rag_settings.py`
