# Agent · 知识库 · 记忆（Context）

本上下文描述系统的「AI Agent 工作台」：把生成 PPT 的智能体统一到一个可管理的工作台中，
并为其提供跨轮记忆与 RAG 知识库引用能力。术语在此锁定，其他文档/代码/对话一律以此为准。

## Language

**Agent**：
一个在 Agent 工作台注册、有固定职责与可执行动作集的 AI 智能体（当前：工作报告 PPT Agent、家长会 PPT Agent）。
_Avoid_：机器人、Bot、助手、AI（泛指）

**Agent 工作台（Agent Workbench）**：
统一承载所有 Agent 的页面：选 Agent → 新建对话 → 对话历史 / 上下文 / 记忆 / RAG 引用管理。
_Avoid_：助手页、AI 页、聊天页

**Agent 注册表（Agent Registry）**：
后端维护的 Agent 清单（id、名称、所需上下文类型、系统提示词、可用动作集、是否支持 RAG）。
_Avoid_：Agent 列表、Agent 配置

**context_ref（业务上下文引用）**：
一次会话绑定的业务对象，如 `{kind:'report', id}`、`{kind:'class_ppt', class_id, period}`。
_Avoid_：参数、上下文（泛指）

**Conversation（会话）**：
一个 Agent 与一个 context_ref 绑定的一段持久化对话线程。_Avoid_：聊天、对话（口语）

**Message（消息）**：
会话中的单轮记录（role = user / assistant），持久化存储。_Avoid_：气泡、发言

**短期记忆（Short-term Memory）**：
当前会话的滑动窗口 + 滚动摘要，仅在本会话内生效。_Avoid_：上下文、临时记忆

**长期记忆（Long-term Memory）**：
跨会话保留的用户/Agent 持久事实（结构化键值 + 每次会话结束生成的要点摘要），检索后注入提示词。
_Avoid_：记忆（不区分时）、永久记忆

**Document（文档）**：
用户上传的一份可被切块入库的源文件（标题 + 描述 + 文件），是上传与入库的单位。
_Avoid_：资料、文件、知识

**Chunk（切块）**：
Document 按 token 切分出的检索单元：窗口 512 token、重叠 100 token。_Avoid_：分段、片段

**KnowledgeBase（知识库，KB）**：
Document 的逻辑集合。两种范围：私有库（Private，仅所有者可引用）与广场（Plaza，公开可发现）。
_Avoid_：库、语料、资料集

**Plaza（广场）**：
教师把 Document 公开放入的公共区域，供其他教师发现。_Avoid_：公开库、共享区

**Collection（收录）**：
某用户对一份广场 Document 的**引用**（不复制向量），收录后才可在对话中被引用；作者下架即失效。
_Avoid_：收藏、订阅、收藏夹

**Citation（引用）**：
回答中基于检索命中的 Chunk 给出的来源标注（文档标题 + 片段 + 相似度）。_Avoid_：参考、出处（口语）

**RAG 开关**：
会话级「引用知识库」开关（默认关），可对单条消息临时切换；关闭时不检索、不注入。
_Avoid_：知识库模式、检索开关

## 后台管理 / RAG 运营观测（ADR-0020）

**后台管理（Admin Console）**：
原“RAG 运营”的新名称；承载 RAG 总览、知识资产、检索追踪、任务监控、会话观测、路由测试、评测、设置等 Tab。
_Avoid_：RAG 运营（旧名）

**RAG 状态（RAG status）**：
一次检索的最终状态，取值 hit / no_hit / error / skipped / not_needed；替代把非 RAG 对话计为 zero 的旧口径。
_Avoid_：zero（口语状态）

**命中率（Hit rate）**：
RAG 调用中最终有命中的比例；仅统计实际触发 RAG 的检索，不混入非 RAG 对话。

**零结果率（Zero-result rate）**：
RAG 调用中零命中的比例；非 RAG 对话不参与。

**漏检率（RAG miss rate）**：
需要 RAG 但被跳过的比例（`needs_rag=true` 且 `rag_decision` 以 `skipped_` 开头）。

**组件协同（Component synergy）**：
同一轮中 RAG、工具、Skill、MCP 的组合情况统计，如纯 RAG、纯工具、RAG+工具同轮。

**会话观测（Session observability）**：
按会话聚合 Agent 对话与运行数据，支持“会话 → 轮次 → 轮次详情”三级钻取。

**轮次（Run / Turn）**：
一次用户消息触发的 Agent 运行（`agent_run_traces` 一条记录），内部包含模型/工具/RAG/MCP/Skill 等 span。

**RAG 证据（RAG evidence）**：
任务型对话详情中可折叠展示的检索命中区块，通过 `retrieval_trace_id` 关联。

**PPT 页数对齐（PPT page alignment）**：
目标页数与成品页数一致的任务占比。优先按「PPT 任务契约」统计；无契约但已出片时按实际成品页数补记目标，避免明明产出却显示 0；未指定页数的运行不进入分母。_Avoid_：PPT 产出率（语义不同）

## 家长客服检索域（ADR-0021）

**家长客服专属 Embedding（Parent embedding）**：
管理员在「设置 · 模型配置 · 家长客服共享模型」单独为家长端配置的向量化模型。配置后家长 RAG 落到独立集合 `parent_knowledge__{fingerprint}`，只索引 `visible_to_parents=true` 的文档；未配置时回退系统级 Embedding 与系统集合。_Avoid_：家长向量库（口语）

**父索引（Parent index）**：
家长可见文档在家长专属 Embedding 下的向量索引，与教师知识库索引相互隔离；配置/更换家长 Embedding 后后台按文档哈希增量重建，未变化文档跳过。

**Skill 页面源文件预览（Skill SVG preview）**：
Agent 工作台执行链路里可查看的 Skill 包内文本文件（SVG/HTML/XML/CSS/CSV 等）；SVG 是 PPT 页面源，必须按文本读取，图片类仅提供下载链接。

## 评测验收（ADR-0022）

**评测集（Evaluation set）**：
一组带标注的 query，是评测与发版的唯一验收集；家长客服验收集固定命名为「行舟-家长客服回归集」。_Avoid_：测试集、题库

**检索口径（parent_mode）**：
评测运行打哪个向量集合：跟随评测集 domain（家长客服集 → 家长索引）、强制家长索引、强制系统集合。家长客服评测必须走家长索引，否则测的是教师库检索。_Avoid_：向量库选择

**冻结集（Frozen set）**：
评测集中用于验收、**不参与调参**的用例切片（家长集为 14 条关键用例 + 6 条高频稳定用例 = 20 条）；基线确立后不再修改，改动即重建基线。_Avoid_：固定集、验收集

**关键用例（Critical case）**：
`business_criticality=critical` 的业务红线用例（收费合规、退费、安全、承诺诱导等），单独统计 hit@3。_Avoid_：重要用例

**基线运行（Baseline run）**：
冻结集加固后、进入发版流程前的第一次全量运行（hybrid + rerank on + answer_eval on），冻结回退对比与 Kappa 校准都以它为起点。_Avoid_：首次运行、参考运行

**发行候选运行（Release candidate run）**：
与基线同集、同配置的再次运行，是 `make release` 闸门实际读取的那一次；它必须带齐答案评测、Kappa、基线对比三类证据。_Avoid_：发布运行、最终运行

**验收闸门（Acceptance gate）**：
对发行候选运行自动执行的四条判定：冻结集/关键用例 hit@3 回退 ≤2pp、无依据率 ≤5%、检索异常率 ≤0.1%、Kappa ≥0.6（≥10 对）；结果 pass / fail / skip。_Avoid_：质检、验收检查

**人工仲裁放行（Gate override）**：
`deploy_gate --override --reason "<理由>"`（或 `GATE_OVERRIDE=1 GATE_REASON=... make release`）：`make release` 闸门 fail 时的唯一逃生门，理由与当时失败判定写入审计（`release.gate.override`）；无理由不放行，审计写失败同样阻断。_Avoid_：跳过闸门（静默绕过不合法）

**人工复核（Human review）**：
对评测结果逐条打 0-5 分（维度 correctness）用于校准裁判；按「低/中/高分层各 4 条、含 ≥2 条负例」抽样，单评审。_Avoid_：人工打分（泛指）、抽查

**校准教师（Reviewer）**：
持有 `rag_eval_review` 权限点的教师：仅可对发行候选运行逐条复核打分，不可修改用例、不可发起评测运行；管理员默认承担校准。_Avoid_：评测员（泛指）、审核老师

**裁判一致性（Kappa）**：
LLM 裁判与人工复核的二次加权 Cohen's Kappa；≥0.6 才认为自动评测结论可信，样本 <10 对时闸门不判、但发版证据校验会阻断。_Avoid_：一致率、准确率

## 评测复核与图表渲染（ADR-0024/0025）

**复核连评（Review queue）**：
评测逐条复核以弹窗进行：完整展示裁判五维/理由、生成回答、引用与检索判定，底部 0-5 打分 + 上一条/保存并下一条；结果表提供「已复核 n/总数」进度与「只看未复核」筛选。_Avoid_：表底展开详情、行内打分

**检索视角（Retrieval-only view）**：
纯检索运行（未开答案评测，如 dense/hybrid A/B）的逐条详情：只展示 ranked/标注相关/Bad Case/检索诊断，隐藏裁判与生成回答区，不提供打分入口。人工复核与 Kappa 校准只在开启答案评测的运行上进行。_Avoid_：无详情、详情为空

**图表渲染（Mermaid render）**：
对话与开发文档中的 mermaid 围栏由本地打包的 mermaid（动态 import 懒加载）渲染为 SVG，不依赖外网 CDN；渲染失败时保留源码并显示错误原因、支持重试与复制。_Avoid_：CDN 渲染、静默失败

## 题库领域术语（ADR-0030）

**题库（Question Bank）**：
教师管理的可复用题目集合，按「文档导入 → 规则质检 → AI 校准 → 人工复核 → 发布」流程运行；家长/学生仅可见已发布套卷。_Avoid_：习题、作业（AI 作业走 /assignments，与题库分离）

**套卷（QuestionBankSet）**：
一个已发布或草稿的试卷集合，包含名称、科目、等级、考试年月、题目列表与总分；总分按当前题目分值之和动态重算。_Avoid_：试卷模板（泛指）

**题目（QuestionBankQuestion）**：
单题实体，包含题干、选项、答案、解析、分值、难度、语言、参考代码、知识点、来源摘录与审核状态；草稿/已审核/已发布/已归档四态。_Avoid_：试题（口语）

**质检（Quality Check）**：
上传后先执行零成本规则校验：题号连续性、空题干/选项/答案/解析/参考代码、答案越界、分值非法、章节题数与文档声明动态比对；问题关联题号与来源摘录。_Avoid_：人工审核（质检是规则自动化，审核是人工动作）

**AI 校准（AI Calibration）**：
对规则发现的问题题或用户主动选择的题目，调用「AI 习题」模块模型返回问题、修订建议、置信度与依据；保存修改前后快照，内容哈希命中缓存时不再调用模型，支持对 applied 记录撤回。_Avoid_：AI 判分（校准只负责题目内容修正，不负责做题评分）

**知识点打标（Knowledge Point Tagging）**：
对缺少知识点的题目批量 AI 标注，优先使用对应科目/等级的受控词表，新词进入候选审核，不无审核扩张正式词表；打标可一键撤回，恢复打标前知识点并留痕。_Avoid_：标签（泛指）

**尝试（PracticeAttempt）**：
一次练习/考试会话，包含模式（练习/考试）、题目快照、作答、判分结果与状态；作答基于快照，历史结果不随题库编辑变化；交卷即时返回，编程题判分中由后台异步回填；重复提交幂等，返回同一份评分。_Avoid_：作答记录（泛指）

**快照（Snapshot）**：
尝试开始时冻结的题干、选项、标准答案、解析、分值及知识点，用于历史结果稳定性与逐题回看。_Avoid_：题目当前内容（历史结果不依赖当前题库）

**能力图（Ability Map）**：
按知识点统计已完成作答的题数、答对数与正确率，并标注样本量；样本不足时提示「数据不足」，不得据少量题目判定已掌握或薄弱。_Avoid_：强结论（样本不足时禁止）

**能力评语（Ability Comment）**：
基于实际统计数据生成的优势、薄弱知识点与可执行练习建议；相同统计指纹复用缓存，模型不可用时规则降级兜底。_Avoid_：AI 编造建议（评语不得编造数据）

**导入去重（Import Dedup）**：
按源文件 SHA-256 哈希去重，相同文档不允许重复导入；孤儿哈希在源记录无套卷时自动释放，允许重传。_Avoid_：文件名去重（以内容哈希为准，而非文件名）

## 检索链路口径（ADR-0032/0035）

**重排（Rerank）**：
召回 + RRF 融合之后的精排阶段，由重排模型对候选重新打分再截断；默认开启，可按路由豁免（ADR-0038）。_Avoid_：二次排序、重打分

**低置信拒供（Low-confidence abstain）**：
检索最高相关分低于阈值或关键条件不满足时，不注入低质命中，改为明确告知无法依据知识库回答。_Avoid_：强制作答、兜底编造

## 记忆深化（ADR-0036）

**工作记忆（Working Memory）**：
跨会话保留的任务进度（目标、步骤、当前状态），支撑「继续上次任务」；普通问答不产生工作记忆。_Avoid_：任务上下文、进度记忆

**记忆蒸馏（Memory Distillation）**：
会话结束后从对话中抽取稳定偏好、事实与经验写入长期记忆的过程；一次性指令与时变业务数据不入库。_Avoid_：记忆总结（摘要只是其中一环）

**记忆治理（Memory Governance）**：
长期记忆的生命周期规则：召回即强化、未被使用则随时间衰减、超容量按权重淘汰。_Avoid_：记忆清理（泛指）

**记忆评测切片（Memory slice）**：
同一组记忆类评测用例在「记忆开 / 记忆关」两档下的对比运行口径，用于度量记忆注入的净影响。_Avoid_：记忆测试

## 异步 AI 任务

**异步 AI 任务（Async AI task）**：
提交即返回任务号、后台排队执行、前端轮询取结果的长耗时 AI 工作（作业解析、报告/评语生成等）；任务记录持久化，服务重启后未完成任务标记失败并提示重提，不自动重放。_Avoid_：后台任务（泛指）、消息队列（泛指）
