# ADR-0037：发布闸门强制执行 + 人工校准口径收敛（补充 ADR-0022/0028）

- 状态：已采纳
- 日期：2026-12-10
- 关联：ADR-0022、ADR-0024、ADR-0026、ADR-0028

## 背景（Context）

`deploy_gate` 已能对发行候选运行判定 pass / fail / skip（冻结集回退、无依据率、检索异常率、Kappa；Agent 侧另有工具序列闸门），但发布流程没有默认消费它的结果——闸门停留在"干跑/建议"性质，实际约束力为零。同时人工校准样本来源临时凑，Kappa 常因样本不足被判 skip 后不了了之。

## 决策（Decision）

1. **强制执行**：CI 与 `make release` 接入 `deploy_gate`（RAG + Agent 双闸门），返回 fail 即非零退出、默认阻断部署。人工仲裁放行必须显式传 `--override --reason "<理由>"`，放行记录（谁、何时、理由、当时失败的判定项）写入运行审计。
2. **校准口径收敛**：人工复核只对**发行候选运行**执行（不再期待每次评测都标）；抽样以「低/中/高置信分层 + 关键词与裁判结论相斥的**矛盾用例**优先」，单评审，目标产出 ≥10 对有效样本计 Kappa。样本不足时闸门判 skip，但发布证据校验照旧阻断。校准执行人：默认由管理员承担；可在「权限管理 → 后台管理」为指定教师授予后台管理权限参与校准；初期每个发行候选 ≥10 对。**被授权教师的权限边界（最小权限）**：仅可对发行候选运行逐条复核打分，不可修改用例、不可自主发起评测运行、不可查看成本账本。

## 后果（Consequences）

- 发版节奏与评测预算、校准人力绑死：凑不够校准样本＝发不了版。这是 ADR-0022 的本意，不是缺陷。
- `--override` 成为受审计的逃生门；高频 override 本身就是「阈值或用例集需要修订」的信号，评审时应连同 override 记录一起复盘。
- 矛盾用例优先审核会让 Kappa 样本更有信息量（普通一致的样本对 Kappa 贡献小），在样本预算不变的前提下提高校准效率。

## 实施记录（2026-12-10）

- `backend/scripts/deploy_gate.py`：新增 `--override` / `--reason`（等价环境变量 `RAG_GATE_OVERRIDE=1` / `RAG_GATE_REASON`）；放行时写 `RagAdminAudit(action="release.gate.override")`（理由、当时失败判定项、退出码、运行 ID）；只给 `--override` 不给理由仍按阻断处理；审计写入失败同样阻断（不可静默绕过）。
- `Makefile release`：`GATE_SET_NAME` 未设置即中止（原为警告跳过）；闸门失败仅允许 `GATE_OVERRIDE=1 GATE_REASON="<理由>"` 人工仲裁放行，变量透传进发版容器。
- `.github/workflows/ci.yml`：新增「发布闸门默认阻断冒烟」步骤——无评测集时 `deploy_gate` 必须 exit=2（守护默认拒绝）。
- 教师校准最小权限：新增权限点 `rag_eval_review`（迁移 `c00000000010`，默认关闭），人工复核打分接口（`/admin/rag/eval/results/{id}/human-score`）改用该权限；被授权教师仅能逐条打分，建集/跑运行仍需原权限点。
- 发行候选与复核队列（2026-12-10）：`rag_eval_runs.release_candidate`（迁移 `c00000000011`，同集至多一个，仅 done 运行可标记）——`POST /admin/rag/eval/runs/{id}/release-candidate` 标记、`DELETE /admin/rag/eval/sets/{id}/release-candidate` 取消（均写审计）；`GET /admin/rag/eval/review-queue?set_id=`（权限 `rag_eval_review`）按「矛盾用例（关键词覆盖与裁判结论相斥）→ 低/中/高裁判置信分层 → 无裁判 → 已复核」排序，组内关键用例优先；`deploy_gate` 改为优先消费发行候选运行（无标记时退化为最近一次完成运行），保证闸门校验的正是人工校准过的那次运行。
- 双闸门候选强制（2026-12-16）：`deploy_gate` 新增 `--require-candidates`（环境变量 `RAG_GATE_REQUIRE_CANDIDATES=1`）与 `agent_eval_runs.release_candidate`（迁移 `c00000000012`）；闸门通过之外，RAG 与 Agent 闸门消耗的运行都必须是发行候选，否则退出非零阻断部署。`Makefile release` 默认带上 `--require-candidates`；人工仲裁放行（`--override --reason`）仍可应急放行，但候选问题会记入审计 detail 的 `candidate_problems`，保证放行不静默。

