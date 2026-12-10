# 质检线（Backend + Frontend + Docs）
# 后端依赖需 uv + 科学上网安装；前端依赖需 npm install。

.PHONY: help install install-ai setup lint format test run frontend dev check release

help:
	@echo "Child Code 质检线"
	@echo "  make install     安装后端依赖（uv sync --extra dev）"
	@echo "  make install-ai  额外安装 AI 可选依赖"
	@echo "  make setup       安装后端+前端依赖"
	@echo "  make lint        后端 ruff 检查"
	@echo "  make format      后端 ruff 格式化"
	@echo "  make test        后端 pytest 测试"
	@echo "  make run         启动后端开发服务（8000）"
	@echo "  make frontend    启动前端开发服务（5173）"
	@echo "  make check       依次执行 lint + test"
	@echo "  make release     生产发版：构建 → 评测闸门（GATE_SET_NAME 必填；闸门运行需为候选）→ 上线"
	@echo "                  闸门未过时可用 GATE_OVERRIDE=1 GATE_REASON=\"<理由>\" 人工仲裁放行（写入审计）"

install:
	cd backend && uv sync --extra dev

install-ai:
	cd backend && uv sync --extra ai

setup: install
	cd frontend && npm install

lint:
	cd backend && uv run ruff check .

format:
	cd backend && uv run ruff format .

test:
	cd backend && uv run pytest

run:
	cd backend && uv run uvicorn app.main:app --reload --port 8000

frontend:
	cd frontend && npm run dev

check: lint test
	@echo "All checks passed."

# 生产发版：先构建新镜像，用新镜像跑评测闸门（读线上库），通过后才上线。
# 用法：GATE_SET_NAME="行舟-家长客服回归集" make release
# 发布证据要求（硬性）：answer_eval=on、人工复核 ≥10 对且四指标 SLA 达标、存在基线运行，
# 且闸门消耗的运行必须是发行候选（--require-candidates：人工复核过的对象；开启 Agent 闸门时两侧都要）。
# 闸门为强制项（ADR-0037）：未设置 GATE_SET_NAME 直接中止；
# 闸门未通过时，仅允许 GATE_OVERRIDE=1 GATE_REASON="<理由>" 显式人工仲裁放行，
# 放行记录由 deploy_gate 写入审计（release.gate.override），禁止静默跳过。
release:
	@if [ -z "$$GATE_SET_NAME" ]; then \
		if [ "$$GATE_OVERRIDE" = "1" ] && [ -n "$$GATE_REASON" ]; then \
			echo "警告：未设置 GATE_SET_NAME，评测闸门整体跳过（人工仲裁：$$GATE_REASON）"; \
		else \
			echo "错误：未设置 GATE_SET_NAME，评测闸门为发版强制项（ADR-0037）。" >&2; \
			echo "      如确需应急放行：GATE_OVERRIDE=1 GATE_REASON=\"<理由>\" make release" >&2; \
			exit 1; \
		fi; \
	fi
	docker compose build backend
	@if [ -n "$$GATE_SET_NAME" ]; then \
		docker compose run --rm -T -e RAG_GATE_OVERRIDE="$$GATE_OVERRIDE" -e RAG_GATE_REASON="$$GATE_REASON" backend /srv/app/.venv/bin/python -m scripts.deploy_gate \
			--set-name "$$GATE_SET_NAME" --require-answer --require-calibration --require-baseline --require-candidates \
			|| { echo "评测闸门未通过（或闸门运行不是发行候选），已中止发版（人工仲裁请设置 GATE_OVERRIDE=1 GATE_REASON=...）"; exit 1; }; \
	fi
	docker compose up -d
	@echo "发版完成：docker compose ps 查看状态"