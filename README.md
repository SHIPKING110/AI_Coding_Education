# 行舟智能编程教育系统

> 面向少儿编程培训机构的一体化教务与 AI 助手平台：把课后反馈、周期报告、学员评估、家长会 PPT、AI 习题、知识库检索与用量成本，收进同一套系统。

![系统登录页](docs/screenshots/overview.png)

> 当前仓库已收录 52 张界面截图：管理端基础 8 张、教师端 19 张、家长端 12 张、管理员后台 11 张、通用入口 2 张，全部链接可直接预览。`overview.png` 实为登录页截图（系统无独立首页，`/` 重定向到 `/students`）；独立的 `/login` 页面见 [login.png](docs/screenshots/login.png)。

## 核心能力

- **教师提效**：AI 生成课后反馈、日报/周报/季度/年度总结、学员评估与家长会 PPT 草稿，人工审核后发布
- **教务数字化**：学员、班级、教师、排课、考勤、课时包、催缴名单全流程在线
- **家长/学员自助**：客户端查看课时余量、反馈、作业并完成订阅
- **AI 工作台**：Agent 对话、工具调用、技能包与知识库
- **知识库与评测（RAG）**：知识资产、检索路由、追踪、任务、会话观测、版本化评测锚点与离线回归；家长独立检索域 + 文档级多样性控制
- **用量与成本**：全链路 Token 计价、预算告警、月度对账与模块成本归因
- **细粒度权限**：角色 + 权限键 + 职务预设，逐接口鉴权

## 功能模块

| 模块 | 说明 |
| --- | --- |
| 学员 / 班级 / 教师 | 档案、分班、带教绑定、课时状态与催缴 |
| 排课与考勤 | 排课、到课、划课时，驱动课时消耗 |
| 课后反馈 | 逐生反馈、AI 草稿、家长可见 |
| 报告与总结 | 日报/周报/季度/年度总结、PPT 生成 |
| 学员评估 | 三个月综合评估、家长会 PPT |
| AI 习题 | 题库导入去重、动态质检、AI 校准、发布作业、快照作答与批改 |
| Agent 工作台 | 对话、工具、技能包、分享 |
| 教学服务 | 家长会话回复 |
| 财务 | 订单、收款、退费、薪资 |
| 后台管理（RAG） | 资产、路由、评测锚点、离线评测、追踪、任务、会话、设置 |
| 用量与成本 | 计价、预算、对账、成本归因 |

## 系统截图

当前仓库已收录 52 张界面截图：管理端基础 8 张、教师端 19 张、家长端 12 张、管理员后台 11 张、通用入口 2 张，全部链接可直接预览。

管理端已收录的界面（教师是否可见由权限决定）：

| 学员管理 | 排课与考勤 | 课后反馈 | 学员评估 |
| --- | --- | --- | --- |
| ![学员管理](docs/screenshots/students.png) | ![排课与考勤](docs/screenshots/schedules.png) | ![课后反馈](docs/screenshots/feedbacks.png) | ![学员评估](docs/screenshots/evaluations.png) |

后台管理：[评测截图](docs/screenshots/rag-eval.png) · [用量与成本截图](docs/screenshots/usage.png) · [开发文档截图](docs/screenshots/docs.png)。`overview.png` 实为**登录页截图**（系统无独立首页，`/` 重定向到 `/students`）；独立的 `/login` 页面见 [login.png](docs/screenshots/login.png)。

## 截图目录

文件统一放在 `docs/screenshots/`，以下目录覆盖路由中实际存在的教师端和家长端页面，全部链接已可打开。截图使用演示数据或脱敏，避免公开学员和家长隐私。

### 教师端（`AdminLayout`；建议 1600×900）

| 页面 / 场景 | 路由或入口 | 截图文件 | 状态 |
| --- | --- | --- | --- |
| 学员管理 | `/students` | [students.png](docs/screenshots/students.png) | 已有（共用管理端截图） |
| 催缴名单 / 续费跟进（非侧栏入口） | `/collection` | [teacher-collection.png](docs/screenshots/teacher-collection.png) | 已有 |
| 招生邀约 | `/invitations` | [teacher-invitations.png](docs/screenshots/teacher-invitations.png) | 已有 |
| 班级管理 | `/classes` | [teacher-classes.png](docs/screenshots/teacher-classes.png) | 已有 |
| 教师管理 | `/teachers` | [teacher-teachers.png](docs/screenshots/teacher-teachers.png) | 已有 |
| 设置（需相应权限） | `/settings` | [teacher-settings.png](docs/screenshots/teacher-settings.png) | 已有 |
| 排课与考勤 | `/schedules` | [schedules.png](docs/screenshots/schedules.png) | 已有（共用管理端截图） |
| 排课详情 | `/schedules/:id` | [teacher-schedule-detail.png](docs/screenshots/teacher-schedule-detail.png) | 已有 |
| 课时包管理 | `/packages` | [teacher-packages.png](docs/screenshots/teacher-packages.png) | 已有 |
| 课后反馈 | `/feedbacks` | [feedbacks.png](docs/screenshots/feedbacks.png) | 已有（共用管理端截图） |
| 报告·总结 | `/reports` | [teacher-reports.png](docs/screenshots/teacher-reports.png) | 已有 |
| 总结页 | `/summaries` | [teacher-summaries.png](docs/screenshots/teacher-summaries.png) | 已有 |
| 学员评估 / 家长会 PPT | `/evaluations` | [evaluations.png](docs/screenshots/evaluations.png) | 已有（共用管理端截图） |
| 学员评估（指定学员） | `/students/:id/evaluations` | [teacher-student-evaluations.png](docs/screenshots/teacher-student-evaluations.png) | 已有 |
| Agent 工作台 | `/agents` | [teacher-agents.png](docs/screenshots/teacher-agents.png) | 已有 |
| 教学服务（需权限） | `/service` | [teacher-service.png](docs/screenshots/teacher-service.png) | 已有 |
| AI 习题 / 作业 | `/assignments` | [teacher-assignments.png](docs/screenshots/teacher-assignments.png) | 已有 |
| 题库 | `/question-bank` | [teacher-question-bank.png](docs/screenshots/teacher-question-bank.png) | 已有 |
| 批改中心 | `/grading` | [teacher-grading.png](docs/screenshots/teacher-grading.png) | 已有 |
| 提交批改 | `/assignments/:id/submissions` | [teacher-submission-grading.png](docs/screenshots/teacher-submission-grading.png) | 已有 |
| 财务管理（需权限） | `/finance` | [teacher-finance.png](docs/screenshots/teacher-finance.png) | 已有 |
| 个人信息 | `/profile` | [teacher-profile.png](docs/screenshots/teacher-profile.png) | 已有 |
| 通知 | 侧栏通知铃铛（非独立路由） | [teacher-notifications.png](docs/screenshots/teacher-notifications.png) | 已有 |

教师端不可进入管理员专属后台管理 `/rag/*`、权限管理 `/permissions`、用量 `/usage` 或开发文档 `/docs/*`；不要用管理员截图冒充教师权限视图。

### 家长端（`ClientLayout`；建议 390×844）

| 页面 / 场景 | 路由或入口 | 截图文件 | 状态 |
| --- | --- | --- | --- |
| 首页 / 多孩切换 | `/client/home` | [parent-home.png](docs/screenshots/parent-home.png) | 已有 |
| 我的 / 个人信息 | `/client/profile` | [parent-profile.png](docs/screenshots/parent-profile.png) | 已有 |
| 课后反馈 | `/client/feedbacks` | [parent-feedbacks.png](docs/screenshots/parent-feedbacks.png) | 已有 |
| 学员评估 | `/client/evaluations` | [parent-evaluations.png](docs/screenshots/parent-evaluations.png) | 已有 |
| 教学服务 / 家长咨询 | `/client/service` | [parent-service.png](docs/screenshots/parent-service.png) | 已有 |
| 作业列表 | `/client/assignments` | [parent-assignments.png](docs/screenshots/parent-assignments.png) | 已有 |
| 作业详情 | `/client/assignments/:id` | [parent-assignment-detail.png](docs/screenshots/parent-assignment-detail.png) | 已有 |
| 题库 | `/client/question-bank` | [parent-question-bank.png](docs/screenshots/parent-question-bank.png) | 已有 |
| 题目练习 | `/client/practice/:id` | [parent-practice.png](docs/screenshots/parent-practice.png) | 已有 |
| 课时包 | `/client/packages` | [parent-packages.png](docs/screenshots/parent-packages.png) | 已有 |
| 订单 | `/client/orders` | [parent-orders.png](docs/screenshots/parent-orders.png) | 已有 |
| 消息通知 | `/client/notifications` | [parent-notifications.png](docs/screenshots/parent-notifications.png) | 已有 |

`/client/*` 也供学员使用；上述目录以**家长身份**采集。客户端底部导航只显示“首页 / 题库 / 我的”，其余页面由站内入口进入；家长专属的服务、课时包、订单不要用学员账号拍摄。

<details>
<summary>教师端截图预览（全部已到齐，可直接预览）</summary>

#### 学员管理、催缴与招生
![学员管理](docs/screenshots/students.png)

![催缴名单](docs/screenshots/teacher-collection.png)
![招生邀约](docs/screenshots/teacher-invitations.png)
![班级管理](docs/screenshots/teacher-classes.png)
![教师管理](docs/screenshots/teacher-teachers.png)
![教师设置](docs/screenshots/teacher-settings.png)

#### 教学与服务
![排课与考勤](docs/screenshots/schedules.png)
![排课详情](docs/screenshots/teacher-schedule-detail.png)
![课时包管理](docs/screenshots/teacher-packages.png)
![课后反馈](docs/screenshots/feedbacks.png)
![报告总结](docs/screenshots/teacher-reports.png)
![总结页](docs/screenshots/teacher-summaries.png)
![学员评估](docs/screenshots/evaluations.png)
![指定学员评估](docs/screenshots/teacher-student-evaluations.png)
![教学服务](docs/screenshots/teacher-service.png)

#### AI、批改与账户
![Agent 工作台](docs/screenshots/teacher-agents.png)
![AI 习题与作业](docs/screenshots/teacher-assignments.png)
![题库](docs/screenshots/teacher-question-bank.png)
![批改中心](docs/screenshots/teacher-grading.png)
![提交批改](docs/screenshots/teacher-submission-grading.png)
![财务管理](docs/screenshots/teacher-finance.png)
![个人信息](docs/screenshots/teacher-profile.png)
![通知](docs/screenshots/teacher-notifications.png)

</details>

<details>
<summary>家长端截图预览（全部已到齐，可直接预览）</summary>

![家长首页](docs/screenshots/parent-home.png)
![家长个人信息](docs/screenshots/parent-profile.png)
![家长课后反馈](docs/screenshots/parent-feedbacks.png)
![家长学员评估](docs/screenshots/parent-evaluations.png)
![家长咨询](docs/screenshots/parent-service.png)
![家长作业列表](docs/screenshots/parent-assignments.png)
![家长作业详情](docs/screenshots/parent-assignment-detail.png)
![家长题库](docs/screenshots/parent-question-bank.png)
![家长题目练习](docs/screenshots/parent-practice.png)
![家长课时包](docs/screenshots/parent-packages.png)
![家长订单](docs/screenshots/parent-orders.png)
![家长消息通知](docs/screenshots/parent-notifications.png)

</details>

### 管理员 / 教务端（独立于教师端；建议 1600×900）

| 页面 / 场景 | 路由 | 截图文件 | 状态 |
| --- | --- | --- | --- |
| 管理端概览 | `/` → `/students` | [overview.png](docs/screenshots/overview.png) | 已有 |
| 权限管理（仅管理员） | `/permissions` | [admin-permissions.png](docs/screenshots/admin-permissions.png) | 已有 |
| 后台管理概览 | `/rag/overview` | [admin-rag-overview.png](docs/screenshots/admin-rag-overview.png) | 已有 |
| 资产 | `/rag/assets` | [admin-rag-assets.png](docs/screenshots/admin-rag-assets.png) | 已有 |
| 检索追踪 | `/rag/traces` | [admin-rag-traces.png](docs/screenshots/admin-rag-traces.png) | 已有 |
| 任务 | `/rag/runs` | [admin-rag-runs.png](docs/screenshots/admin-rag-runs.png) | 已有 |
| 会话 | `/rag/sessions` | [admin-rag-sessions.png](docs/screenshots/admin-rag-sessions.png) | 已有 |
| 家长会话 | `/rag/parent-sessions` | [admin-rag-parent-sessions.png](docs/screenshots/admin-rag-parent-sessions.png) | 已有 |
| 路由 | `/rag/routes` | [admin-rag-routes.png](docs/screenshots/admin-rag-routes.png) | 已有 |
| 评测 | `/rag/eval` | [rag-eval.png](docs/screenshots/rag-eval.png) | 已有 |
| Agent 评测 | `/rag/agent-eval` | [admin-rag-agent-eval.png](docs/screenshots/admin-rag-agent-eval.png) | 已有 |
| RAG 设置 | `/rag/settings` | [admin-rag-settings.png](docs/screenshots/admin-rag-settings.png) | 已有 |
| 用量与成本（管理员/教务） | `/usage` | [usage.png](docs/screenshots/usage.png) | 已有 |
| 个性化设置（仅管理员） | `/personalize` | [admin-personalize.png](docs/screenshots/admin-personalize.png) | 已有 |
| 开发文档（管理员/教务） | `/docs/:slug` | [docs.png](docs/screenshots/docs.png) | 已有 |

### 通用入口与分享（建议 1600×900）

| 页面 / 场景 | 路由 | 截图文件 | 状态 |
| --- | --- | --- | --- |
| 登录页（选择教师或家长账号） | `/login` | [login.png](docs/screenshots/login.png) | 已有 |
| Agent 对话分享 | `/share/:token` | [shared-conversation.png](docs/screenshots/shared-conversation.png) | 已有 |

上表的图片路径已全部预填，全部链接可直接打开。截图使用演示数据或脱敏，避免公开学员和家长隐私。

## 技术栈

| 层 | 技术 |
| --- | --- |
| 前端 | Vue 3 + TypeScript + Vite + Pinia + Vue Router |
| 后端 | FastAPI + Pydantic + SQLAlchemy + Alembic + PostgreSQL |
| 模型接入 | **LangChain**（langchain-core / langchain-openai）：ChatOpenAI、OpenAIEmbeddings、原生 function calling |
| Agent 编排 | 自研 **Plan-and-Run** 多轮工具调用（意图路由 + 规划器 + 记忆 + 兜底） |
| 向量检索 | **ChromaDB**（按 embedding 指纹分片）+ 两阶段检索 + Rerank 熔断 |
| 工具协议 | **MCP**（Streamable HTTP / JSON-RPC） |
| 沙箱执行 | **E2B 2.31 / 百炼 Sandbox** 运行 Skill 脚本 |
| 文档产物 | python-pptx / pypdf / python-docx / reportlab |
| 部署 | Docker Compose + Nginx |

> 说明：系统**深度使用 LangChain**；**LangGraph** 仅在 `ai` 可选依赖中声明预留，当前代码未使用，Agent 编排为自研 Plan-and-Run。详见 [AI 与 Agent 架构](frontend/src/docs/ai-agent.md)。

## AI 与 Agent 技术亮点

- **意图路由**：规则 + LLM 分类，自动决定检索、业务工具、PPT、MCP 等链路
- **Plan-and-Run**：原生 function calling 多轮规划，带轮次/次数/耗时预算、去重与启发式兜底
- **记忆体系**：短期窗口 + 摘要 + 长期记忆（Top-K）+ 工作记忆，异步蒸馏
- **工具生态**：业务查询、只读 SQL（白名单/脱敏/限流）、联网搜索、知识检索、Skill、MCP
- **沙箱执行**：E2B / 百炼隔离运行脚本，产物自动回传
- **RAG 工程**：Embedding 指纹分片、两阶段检索、Rerank 熔断、家长独立检索域；文档级多样性控制（top_k=6 + per_doc_cap=2 + diversity floor）、版本化评测锚点与离线回归；父子切分保留开关（默认关闭）
- **可观测与成本**：span 全链路追踪 + 异步用量记账 + 版本化计价与月度对账

## 快速部署与配置

### 1. 环境准备

| 层 | 要求 |
| --- | --- |
| 后端 | Python 3.13+、uv |
| 前端 | Node.js 18+、npm/pnpm |
| 数据库 | PostgreSQL 16+（本地开发自备；Docker 部署由 compose 自动提供） |

### 2. 配置文件（先改后启动）

复制模板并按环境填写，**切勿将真实 `.env`/`.env.prod` 提交到版本库**：

```bash
cp backend/.env.example backend/.env
cp .env.prod.example .env.prod
```

关键配置项：

| 文件 | 配置项 | 说明 |
| --- | --- | --- |
| backend/.env | `DATABASE_URL` | 本地数据库连接串，默认 `postgresql+psycopg://postgres:postgres@localhost:5432/child_code` |
| backend/.env | `SECRET_KEY` | 生产环境务必替换：`uv run python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| backend/.env | `LLM_API_KEY` / `LLM_BASE_URL` | AI 出题/评估所需；留空则相关功能返回兜底 |
| .env.prod | `POSTGRES_PASSWORD` | 数据库强密码，compose 会强制校验 |
| .env.prod | `SECRET_KEY` | 生产环境启动时强校验，不合规直接拒绝启动 |
| .env.prod | `SEED_ADMIN_*` | 首次部署用的首个管理员账号，建好后可删除 |
| .env.prod | `CORS_ORIGINS` | 前后端分域名部署时追加前端域名（逗号分隔） |

Schema 策略：`SCHEMA_ENSURE_MODE=auto` 首次自动建表/补列；存量库完成 `alembic stamp a00000000000` 后建议切 `verify`（只读校验，不自动变更表结构）。

### 3. 本地开发部署

后端：

```bash
cd backend
uv sync --extra dev
cp .env.example .env            # 修改 DATABASE_URL、SECRET_KEY
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000
```

前端（另开终端）：

```bash
cd frontend
npm install
npm run dev                     # http://127.0.0.1:5173，/api 代理到 8000
```

### 4. Docker 生产部署（推荐）

```bash
cp .env.prod.example .env.prod    # 填写 POSTGRES_PASSWORD、SECRET_KEY 等
docker compose up -d --build      # 默认 http://127.0.0.1:8080
docker compose exec backend .venv/bin/python scripts/seed_admin.py
```

服务说明：`db`（PostgreSQL 16）、`backend`（FastAPI）、`web`（前端 Nginx）。如需离线答案质量评测，另启调度服务：

```bash
docker compose build backend
docker compose --profile scheduler up -d scheduler
```

### 5. 验证清单

- [ ] 浏览器打开 `http://127.0.0.1:8080`，出现登录页
- [ ] 用 `SEED_ADMIN_USERNAME`/`SEED_ADMIN_PASSWORD` 登录，进入后台管理
- [ ] 后端接口文档 `http://127.0.0.1:8000/docs` 正常（本地开发模式）
- [ ] 账号密码均为强随机，首次登录后建议立即修改

### 6. 生产检索配置（已生效）

- 检索路由 `parent_service`：`top_k=6 / per_doc_cap=2 / diversity_min_docs=5 / diversity_score_ratio=0.6`
- 父子切分：`parent_chunk_size=0`（实验未通过，保留开关与 metadata，默认关闭）
- 所有检索配置走 `rag_settings` 版本化 + 审计，可一键回滚

公网部署（云服务器选择、域名/备案、宝塔反代、HTTPS、备份与排障）请看 [新手公网部署全流程](docs/deploy-beginner.md)。


## 文档导航

**应用内开发文档**：登录后访问 `/docs`（管理员/教务可见），按模块组织、支持搜索与目录定位。

| 文档 | 文件 |
| --- | --- |
| 文档首页 | [frontend/src/docs/index.md](frontend/src/docs/index.md) |
| 系统架构 | [frontend/src/docs/architecture.md](frontend/src/docs/architecture.md) |
| AI 与 Agent 架构 | [frontend/src/docs/ai-agent.md](frontend/src/docs/ai-agent.md) |
| 权限体系 | [frontend/src/docs/permissions.md](frontend/src/docs/permissions.md) |
| 业务模块 | [frontend/src/docs/modules.md](frontend/src/docs/modules.md) |
| 后台管理（RAG） | [frontend/src/docs/rag-admin.md](frontend/src/docs/rag-admin.md) |
| 评测数据规格 | [frontend/src/docs/rag-eval-spec.md](frontend/src/docs/rag-eval-spec.md) |
| 评测基线快照 | [docs/eval/baseline-snapshot.md](docs/eval/baseline-snapshot.md) |
| RAG 修复与多样性控制 | [docs/eval/child-code-retrieval-remediation-plan.md](docs/eval/child-code-retrieval-remediation-plan.md) · [ADR-0032](docs/adr/adr-0032-production-diversity-control.md) |
| 评测指标解读 | [frontend/src/docs/rag-eval-metrics.md](frontend/src/docs/rag-eval-metrics.md) |
| RAG 检索调优与基线 | [frontend/src/docs/rag-retrieval-tuning.md](frontend/src/docs/rag-retrieval-tuning.md) |
| 用量与成本 | [frontend/src/docs/usage-cost.md](frontend/src/docs/usage-cost.md) |
| 接口约定 | [frontend/src/docs/api.md](frontend/src/docs/api.md) |
| 部署与运维 | [frontend/src/docs/ops.md](frontend/src/docs/ops.md) |

其他资料：

- 产品需求：[docs/prd/PRD.md](docs/prd/PRD.md)
- 架构决策：[docs/adr/README.md](docs/adr/README.md)
- Agent RAG 产品规格：[docs/product/agent-rag-spec.md](docs/product/agent-rag-spec.md)
- **API 端点总览（自动生成）**：[docs/api-overview.md](docs/api-overview.md)
- **架构加固计划（M-A/WS1–WS6）**：[docs/plan/architecture-v2-hardening.md](docs/plan/architecture-v2-hardening.md)
- **新手公网部署全流程（云服务器/域名/备案/HTTPS/堡塔多机管理）**：[docs/deploy-beginner.md](docs/deploy-beginner.md)
- **上线发布检查单**：[docs/release-checklist.md](docs/release-checklist.md)
- 术语表：[docs/glossary.md](docs/glossary.md)
- 评测导入规格：[docs/rag-eval-import-format.md](docs/rag-eval-import-format.md)

## 目录结构

```text
backend/   FastAPI 应用、模型、迁移、测试
frontend/  Vue 3 应用（管理端 + 客户端 H5）
docs/      PRD、ADR、术语表、规格说明、截图
deploy/    部署相关
```

## 权限与安全

- 角色：管理员 / 教务 / 教师 / 家长 / 学员
- 教师按权限键逐项开关，敏感模块默认关闭
- 敏感配置（数据库口令、密钥、模型 Key）不入库、不写日志

## 质量保障

```bash
cd backend && uv run ruff check .
cd backend && uv run pytest            # 全量 + 覆盖率护栏（CI 阈值 62%）
cd frontend && npm run lint && npm run test && npm run build
```

CI（GitHub Actions）在每次推送运行：后端 ruff + 空库迁移重放 + pytest 覆盖率护栏；前端 eslint + vitest + 类型检查/构建；镜像构建冒烟。

## RAG 检索与评测基线（2026-11，历史归档）

> 最新口径与生产配置见上文「评测与回归（2026-12）」及 `docs/eval/baseline-snapshot.md`。

- **数据卫生 + 口径修复**：`answerability` 优先于历史 `relevant`，补齐 5 条桶 B 数据问题；118 可答锚点 hit@5 0.8136。
- **文档级多样性控制**：`parent_service` 路由启用 `top_k=6 / per_doc_cap=2 / diversity_min_docs=5 / score_ratio=0.6`，全量 hit@5 0.7203 → 0.7966；生产同口径 47 条子集 hit@5 0.7447 → 0.8511、加权 completeness +3.7%、拒答率 -2.13pp。
- **父子切分实验**：`parent_chunk_size=1024` 答案层 completeness 反降、上下文 2.67×，已回滚为 0；检索层新增开关，配置为 0 时不再回填历史父块。
- **版本化与回滚**：所有配置走 `rag_settings` 版本化 + 审计，可一键回滚。

详见：

- 开发文档：[RAG 检索调优与基线](frontend/src/docs/rag-retrieval-tuning.md)
- 评测记录：[baseline-snapshot.md](docs/eval/baseline-snapshot.md)
- 决策记录：[ADR-0032](docs/adr/adr-0032-production-diversity-control.md)、[ADR-0033](docs/adr/adr-0033-parent-split-rejected.md)

## 评测与回归（2026-12）

- **评测锚点**：`RagEvalRun.is_baseline` 标记回归基准，闸门优先与锚点对比，避免“只跟上一次比”的缓慢漂移。
- **离线评测**：低峰调度（`docker compose --profile scheduler up -d scheduler`）自动跑答案质量 6 维，结果入 `RagEvalRun`。
- **当前基线（cv32，118 可答）**：hit@3 0.6356、hit@5 0.8136；冻结/关键集 hit@3 1.0。
- **生产检索配置**：`parent_service` 路由 `top_k=6 / per_doc_cap=2 / diversity_min_docs=5 / diversity_score_ratio=0.6`，生产同口径 47 条子集 hit@5 0.8511、加权 completeness 1.5402。
- **父子切分**：`parent_chunk_size=0`（实验未通过，保留 metadata 与开关，默认关闭）。
- **回归资产**：`backend/evals/datasets/`、`docs/eval/`、ADR-0031～0033；CI 含后端 ruff + 空库迁移重放 + pytest 覆盖率护栏、前端 lint/test/build、eval-regression 指标。

```bash
cd backend
uv run ruff check .
uv run pytest -q --cov=app --cov-fail-under=62
```

## 许可证

内部项目，未经授权请勿外传。
