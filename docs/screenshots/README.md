# 截图目录与采集清单

[项目 README 的完整截图目录](../../README.md#截图目录)按教师端、家长端、管理员/教务端列出每个页面的**路由、文件名和当前状态**；本页提供采集用的文件名速查。目录以 `frontend/src/router/index.ts` 的真实路由与两个布局中的导航为准。

目前已有 **52 张**截图：管理端基础 8 张、教师端 19 张、家长端 12 张、管理员后台 11 张、通用入口 2 张，全部链接均可直接打开。

| 现有文件 | 内容 | 建议尺寸 |
| --- | --- | --- |
| [overview.png](overview.png) | **登录页**（`/` 重定向 `/students`，系统无独立首页） | 1600×900 |
| [students.png](students.png) | 学员管理 | 1600×900 |
| [schedules.png](schedules.png) | 排课与考勤 | 1600×900 |
| [feedbacks.png](feedbacks.png) | 课后反馈 | 1600×900 |
| [evaluations.png](evaluations.png) | 学员评估 | 1600×900 |
| [rag-eval.png](rag-eval.png) | 后台管理 · 评测 | 1600×900 |
| [usage.png](usage.png) | 用量与成本 | 1600×900 |
| [docs.png](docs.png) | 开发文档 | 1600×900 |

## 教师端（已补齐；1600×900）

教师端 19 张已全部放入 `docs/screenshots/`，可在根 [README 教师端截图目录](../../README.md#教师端adminlayout；建议-1600×900) 中直接预览。文件名与路由对应如下：

| 页面或场景 | 路由或入口 | 截图文件 |
| --- | --- | --- |
| 催缴名单 / 续费跟进（非侧栏入口） | `/collection` | [teacher-collection.png](teacher-collection.png) |
| 招生邀约 | `/invitations` | [teacher-invitations.png](teacher-invitations.png) |
| 班级管理 | `/classes` | [teacher-classes.png](teacher-classes.png) |
| 教师管理 | `/teachers` | [teacher-teachers.png](teacher-teachers.png) |
| 设置（需权限） | `/settings` | [teacher-settings.png](teacher-settings.png) |
| 排课详情 | `/schedules/:id` | [teacher-schedule-detail.png](teacher-schedule-detail.png) |
| 课时包管理 | `/packages` | [teacher-packages.png](teacher-packages.png) |
| 报告·总结 | `/reports` | [teacher-reports.png](teacher-reports.png) |
| 总结页 | `/summaries` | [teacher-summaries.png](teacher-summaries.png) |
| 指定学员评估 | `/students/:id/evaluations` | [teacher-student-evaluations.png](teacher-student-evaluations.png) |
| Agent 工作台 | `/agents` | [teacher-agents.png](teacher-agents.png) |
| 教学服务（需权限） | `/service` | [teacher-service.png](teacher-service.png) |
| AI 习题 / 作业 | `/assignments` | [teacher-assignments.png](teacher-assignments.png) |
| 题库 | `/question-bank` | [teacher-question-bank.png](teacher-question-bank.png) |
| 批改中心 | `/grading` | [teacher-grading.png](teacher-grading.png) |
| 提交批改 | `/assignments/:id/submissions` | [teacher-submission-grading.png](teacher-submission-grading.png) |
| 财务管理（需权限） | `/finance` | [teacher-finance.png](teacher-finance.png) |
| 个人信息 | `/profile` | [teacher-profile.png](teacher-profile.png) |
| 通知铃铛 | 侧栏（非独立路由） | [teacher-notifications.png](teacher-notifications.png) |

教师端不可进入管理员专属后台管理 `/rag/*`、权限管理 `/permissions`、用量 `/usage` 或开发文档 `/docs/*`；不要用管理员截图冒充教师权限视图。

## 家长端（已补齐；390×844）

家长端 12 张已全部放入 `docs/screenshots/`，可在根 [README 家长端截图目录](../../README.md#家长端clientlayout；建议-390×844) 中直接预览。`/client/*` 也供学员使用；下方以家长身份列出，课时包、订单、教学服务仅家长可见。

| 路由 | 截图文件 |
| --- | --- |
| `/client/home`（首页 / 多孩切换） | [parent-home.png](parent-home.png) |
| `/client/profile`（我的 / 个人信息） | [parent-profile.png](parent-profile.png) |
| `/client/feedbacks`（课后反馈） | [parent-feedbacks.png](parent-feedbacks.png) |
| `/client/evaluations`（学员评估） | [parent-evaluations.png](parent-evaluations.png) |
| `/client/service`（家长咨询） | [parent-service.png](parent-service.png) |
| `/client/assignments`（作业列表） | [parent-assignments.png](parent-assignments.png) |
| `/client/assignments/:id`（作业详情） | [parent-assignment-detail.png](parent-assignment-detail.png) |
| `/client/question-bank`（题库） | [parent-question-bank.png](parent-question-bank.png) |
| `/client/practice/:id`（题目练习） | [parent-practice.png](parent-practice.png) |
| `/client/packages`（课时包） | [parent-packages.png](parent-packages.png) |
| `/client/orders`（订单） | [parent-orders.png](parent-orders.png) |
| `/client/notifications`（消息通知） | [parent-notifications.png](parent-notifications.png) |

## 管理员 / 教务端（已补齐；1600×900）

已有 `overview.png`、`rag-eval.png`、`usage.png`、`docs.png`；其余路由如下，全部均已到齐：

| 页面 | 路由 | 截图文件 |
| --- | --- | --- |
| 权限管理（仅管理员） | `/permissions` | [admin-permissions.png](admin-permissions.png) |
| 后台管理概览 | `/rag/overview` | [admin-rag-overview.png](admin-rag-overview.png) |
| 资产 | `/rag/assets` | [admin-rag-assets.png](admin-rag-assets.png) |
| 检索追踪 | `/rag/traces` | [admin-rag-traces.png](admin-rag-traces.png) |
| 任务 | `/rag/runs` | [admin-rag-runs.png](admin-rag-runs.png) |
| 会话 | `/rag/sessions` | [admin-rag-sessions.png](admin-rag-sessions.png) |
| 家长会话 | `/rag/parent-sessions` | [admin-rag-parent-sessions.png](admin-rag-parent-sessions.png) |
| 路由 | `/rag/routes` | [admin-rag-routes.png](admin-rag-routes.png) |
| Agent 评测 | `/rag/agent-eval` | [admin-rag-agent-eval.png](admin-rag-agent-eval.png) |
| RAG 设置 | `/rag/settings` | [admin-rag-settings.png](admin-rag-settings.png) |
| 个性化设置（仅管理员） | `/personalize` | [admin-personalize.png](admin-personalize.png) |

## 通用入口与分享（1600×900）

| 页面 | 路由 | 截图文件 |
| --- | --- | --- |
| 登录页 | `/login` | [login.png](login.png) |
| Agent 对话分享 | `/share/:token` | [shared-conversation.png](shared-conversation.png) |

## 采集规范

- 教师/管理端建议 1600×900；家长端建议 390×844，统一使用浅色主题。
- 使用演示数据或打码，避免真实学员、家长、聊天、订单、密钥等敏感内容入库。
- PNG 单张尽量控制在 500KB 内；全部补齐后再统一提交，并把状态从“待补”改为“已有”。
