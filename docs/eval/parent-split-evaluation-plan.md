# 父子文档切分启用计划（parent_chunk_size）

> 目标：在 `child_code规章制度` 等长条款型文档上启用"子块检索 + 父块回填上下文"，解决"检索命中但上下文不完整/答案被截断"的问题。代码已完全支持（`_build_parent_texts` / `index_document` 回填 `parent_text` / `retrieve` 命中后回填），仅配置 `parent_chunk_size=0` 关闭，本计划负责安全开启并验证。

## 1. 背景

当前 `chunk_size=512` 的语义切块在长条款文档（如 `child_code规章制度`）上易出现两类问题：

- **检索命中但上下文不完整**：命中的 512 字子块只覆盖条款的一半，LLM 只看到半条规定，易回答"只知道开头不知道结尾"。
- **答案被截断**：同一文档多个相关分片因 `per_doc_cap=2` / top_k 限制互相挤占，导致关键条款未进上下文。

父子切分方案：向量库仍存 512 字子块（保持检索精度），命中后把同一文档内连续子块聚合成 `parent_chunk_size` 字符的父块回填给 LLM 作为上下文，兼顾"检索精准"与"上下文完整"。

## 2. 现状与已就绪条件

| 项目 | 状态 |
| --- | --- |
| `_build_parent_texts(chunks, parent_size)` | 已实现，`parent_size<=0` 时返回 `[None]`，完全安全 |
| `index_document` 写入 `parent_text` 到 metadata | 已实现，`parent=True` 时写家长专属集合 |
| `retrieve` 命中后从 `meta["parent_text"]` 回填 `c["text"]` | 已实现，保留 `child_text` 便于排障 |
| `rag_settings` 配置键 `parent_chunk_size` | 已存在，默认 `0`（关闭），可回滚 |
| 评测侧 `run.parent_mode` → 家长专属集合 | 已实现，`effective_parent_mode` 存在 |
| `parent_chunk_size` 在生产 | **当前 = 0，未开启** |

## 3. 技术方案

### 3.1 配置层（开关）
- 全局 `parent_chunk_size` 从 `0` 改为 **1024**（512 字子块 ×2 聚合，留足上下文余量，同时不至于把整篇长文档塞进 LLM）。
- `parent_service` 路由保持 `parent_mode=True`（已生效），检索自动走家长专属集合并回填父块。
- 其他路由（`agent_teacher` 等）保持 `parent_chunk_size=0`，不受影响。

### 3.2 索引重建（存量文档）
- 现有文档的向量元数据中无 `parent_text`，需重新索引以生成父块。
- 对 `child_code规章制度` 等长文档优先重建；其余文档可随业务上传时自然覆盖，或批量重建。
- 重建时走 `index_document(doc_id, ..., parent=True)`，会自动聚合 `parent_text` 并写入家长集合。

### 3.3 检索路径（无需改代码）
- `retrieve(parent_mode=True)` 已按 `parent_chunk_size` 聚合并回填；配置开启后立即生效（30s TTL 缓存）。

### 3.4 评测侧
- 在 `parent_service` 路由的 eval run 上设置 `run.parent_mode=True`，与生产同口径；
- 对比开启/关闭 `parent_chunk_size` 的 hit@k 与答案层 completeness。

## 4. 风险与回滚

| 风险 | 缓解 |
| --- | --- |
| 父块过长导致 LLM 上下文爆 token | `parent_chunk_size=1024` 上限，且 `per_doc_cap=2` 限制单文档最多 2 个父块 |
| 重建索引期间旧集合残留 | `delete_document_vectors` 先清旧，再 upsert 新；切换期间旧数据仍可用 |
| 开启后答案质量下降 | 先在 `parent_service` 路由灰度，A/B 对比后决定是否全量；配置版本化，一键回滚 |
| 家长专属 embedding 与系统 embedding 指纹不同导致集合隔离 | 代码已处理（`_collection_name` 按指纹分片），不串味 |

回滚：把 `parent_chunk_size` 改回 `0`，`rag_settings.update_config` 版本化，立即生效。

## 5. 验收标准（A/B 实验）

在 `parent_service` 路由上，对同一 118 条可答用例集做两档对比：

| 档位 | 配置 | 用途 |
| --- | --- | --- |
| A（对照） | `parent_chunk_size=0`，`top_k=6`，`diversity_min_docs=5` | 当前生产口径 |
| B（实验） | `parent_chunk_size=1024`，`top_k=6`，`diversity_min_docs=5` | 开启父子切分 |

通过线（全量 118，真实生成+裁判）：
1. **completeness（已答）**：B ≥ A + 0.15（父块上下文更完整，答案更完整）；
2. **faithfulness**：B ≥ A - 0.1（父块回填不引入幻觉）；
3. **拒答率**：B ≤ A + 0.02（不增加拒答）；
4. **hit@5**：B ≥ A - 0.02（子块检索精度不退化）；
5. **平均上下文字符**：B 可高于 A，但单条不超过 2048 字符；
6. **gate pass**、**frozen/critical hit@3 = 1.0**。

若全部通过 → 生产开启 `parent_chunk_size=1024`；否则回滚为 0。

## 6. 实施步骤

### Step 1：配置准备（0.25 人日）
- 在 `rag_settings.DEFAULTS` 中确认 `parent_chunk_size` 已存在（已存在，默认 0）；
- 编写 `scripts/tmp_enable_parent_split.py`：通过 `rag_settings.update_config` 把全局 `parent_chunk_size` 设为 1024，版本化 + 审计；
- 验证 `get_config()` 返回新值。

### Step 2：存量长文档重建索引（0.5 人日）
- 编写脚本：遍历 `child_code规章制度` 等长文档，对每个文档调用 `index_document(doc_id, ..., parent=True)` 重建；
- 验证 metadata 中 `parent_text` 非空，家长集合分片数增加。

### Step 3：检索-only A/B（0.5 人日，无 LLM）
- 对 118 条可答用例，对比 A/B 档位的 hit@1/3/5、`avg_uniq_docs`、`avg_ctx_chars`；
- 确认 B 的 hit@5 不退化、上下文完整度提升。

### Step 4：答案层 A/B（1 人日，有 LLM 成本）
- 对 40 条分层子集（20 child_code + 20 其他），A/B 档位跑完整"检索 → 生成 → 裁判"；
- 比对 completeness / faithfulness / 拒答率 / 加权 completeness。

### Step 5：全量确认与上线（0.5 人日）
- 若子集通过，全量 118 条确认；
- 通过线后，在 `parent_service` 路由正式启用 `parent_chunk_size=1024`；
- 更新 `docs/eval/baseline-snapshot.md` 记录新锚点。

## 7. 交付物

- [ ] 配置变更：`parent_chunk_size=1024`（生产版本化，audit 记录）
- [ ] 存量长文档重建完成（`child_code规章制度` 等）
- [ ] `docs/eval/parent-split-evaluation-plan.md`：A/B 计划与结果
- [ ] `docs/eval/baseline-snapshot.md`：新增父子切分 A/B 章节
- [ ] `docs/adr/adr-0033-…`（可选）：如需正式 ADR 记录
- [ ] 回滚脚本：把 `parent_chunk_size` 改回 0

## 8. 与已有结论的关系

- 不改变评测口径（cap=1 / top5 保持）；
- 不改变生产 `per_doc_cap=2` / `diversity_min_docs=5`；
- 与前面的 `top_k=6` 多样性控制正交：父子切分解决"上下文完整性"，多样性控制解决"文档覆盖面"，可叠加。

---

**下一步动作**：如确认启用，先执行 Step 1（配置开关）+ Step 3（检索-only A/B），子集通过再进入 Step 4 答案层验证。

---

## 9. 执行结果与最终结论（2026-11-30）

### Step 1：配置开关
- `parent_chunk_size` 0 → 1024，配置版本 **13**，版本化+审计。

### Step 2：存量家长可见文档重建
- 18 篇家长可见文档全部重建，405 chunks，**18/18 带 `parent_text`**，0 失败。
- 注意：项目配置了**家长专属 embedding**，父块写入独立家长集合；评测 anchor（parent_mode=False）不经过该集合。

### Step 3：检索-only（47 条家长可见子集，parent_mode=True）
| 指标 | 值 |
| --- | --- |
| hit@1 / hit@3 / hit@5 | 0.2979 / 0.7447 / 0.8511 |
| parent_filled_hits | 191 |
| avg_child_chars | 1437 |
| avg_parent_chars | **3961（2.76×）** |

结论：父块回填链路正常；hit@k 不受父块影响（父块不参与向量化/排序）。

### Step 4：答案层 A/B（47 条子集，真实生成+裁判）

| 配置 | hit@5 | completeness | faithfulness | 拒答率 | 加权 completeness | ctx chars |
| --- | --- | --- | --- | --- | --- | --- |
| child_only（对照） | 0.8511 | **4.3830** | 4.8936 | 0.6170 | **1.6787** | 1045 |
| parent_filled（实验） | 0.8511 | 4.1064 | 4.8936 | 0.6170 | 1.5728 | **2794** |

**结论：不通过。**
- completeness 不升反降 **-0.2766**（要求 ≥ +0.15）；
- faithfulness、拒答率持平；
- 上下文 **2.67×**（2794 > 单条 2048 上限）；
- hit@5 持平。

### 最终决策：父子切分不启用
- `parent_chunk_size` 回滚 **1024 → 0**，配置版本 **14**；
- 保留已写入的 `parent_text` metadata（不再使用，避免重建成本）；
- 根因判断：这些家长文档以 512 字子块已能覆盖完整条款，1024 父块把**无关相邻条款**也塞进上下文，稀释了关键信息；对 `家长常见540问` 这类超长文档才可能受益。

### 关键代码修复（回滚正确性）
原回填逻辑不检查当前配置，配置回滚后旧 metadata 的 `parent_text` 仍会被使用。已在 `retrieve` 中新增 `parent_split_enabled = parent_chunk_size > 0` 判断：
- `parent_chunk_size=0` 时**不再收集/回填** `parent_text`；
- 验证：回滚后 47 条子集 `parent_filled_hits=0`，上下文回到 1437 字符。

### 后续可选方向（不做默认）
- 只对**超长文档**（如 `家长常见540问`）按文档粒度启用父块，而非全局 1024；
- 或把父块限制为"命中子块前后各 1 块"（约 768–1024 字符），降低无关内容稀释；
- 在启用前必须重复 Step 4 子集 A/B。若不通过则保持关闭。
