FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai \
    UV_LINK_MODE=copy

# PyPI 镜像：国内网络直连官方源易超时，默认走清华镜像；
# 如需官方源，构建时 --build-arg UV_INDEX_URL=https://pypi.org/simple 覆盖
ARG UV_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
ENV UV_DEFAULT_INDEX=$UV_INDEX_URL

# tzdata：让容器内 datetime.now() 与 DB 会话时区一致（业务时间为北京时间）
RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv/app

# uv 可执行文件（多阶段复制，避免残留构建工具）
# 固定 digest：ghcr.io 在国内网络拉取易卡死；该 digest 已验证可用（动作等价于 uv:latest 的已验证版本）。
# 升级 uv 时改这里的 digest 并跑一遍部署闸门验证。
COPY --from=ghcr.io/astral-sh/uv:latest@sha256:96f40d3904aad8d0bd010539001d36c8e2188b981e1334471a90c4a1d93bb490 /uv /usr/local/bin/uv

# 依赖安装层：仅当 pyproject/uv.lock 变化时重建（uv.lock 纳入版本库保证可复现）
# --extra ai：装 AI 运行依赖（langchain/chromadb 等走清华镜像，国内可直连）；
# 不含 ai-local（sentence-transformers+torch 体积大，生产 embedding 走 API，无需本地权重）
# cache 挂载复用已下载的 wheel，重试构建不用从头下载
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project --extra ai
# 构建期冒烟：AI 关键依赖缺失直接失败，不流到运行时才暴露
RUN .venv/bin/python -c "import langchain_openai, chromadb; print('ai deps ok')"

# Skill 运行时依赖（广场共享 Skill 内置能力，随镜像固化，避免每教师重复安装）
# 与业务依赖隔离在独立文件：加/改 Skill 依赖时只重建这一层
COPY requirements-skills.txt ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv pip install --python .venv/bin/python -r requirements-skills.txt \
    && .venv/bin/python -c "import pptx, yaml, PIL, fitz; print('skill deps ok')"

COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./
COPY scripts ./scripts
# 评估套件：RAG/Agent 离线评估脚本与数据集（只读，不参与运行时，便于容器内直接跑评估）
COPY evals ./evals
COPY seed_skills ./seed_skills

# 上传目录与本地数据目录（compose 中挂载命名卷持久化）
RUN mkdir -p uploads data
VOLUME ["/srv/app/uploads", "/srv/app/data"]

EXPOSE 8000

# 入口脚本：先跑 alembic 迁移再启动（见 entrypoint.sh 与 ADR-0029）
COPY entrypoint.sh ./
# Windows 检出可能带 CRLF；exec 会因 shebang 尾部 \r 报 "no such file or directory"，构建期统一为 LF
RUN sed -i 's/\r$//' entrypoint.sh && chmod +x entrypoint.sh
ENTRYPOINT ["./entrypoint.sh"]

# 单 worker：AI 出题/评估任务状态在进程内存（ThreadPool + dict），多 worker 会导致
# 建任务与轮询落到不同进程而 404；需要扩容时先把任务状态外置（DB/Redis）再加 worker
CMD [".venv/bin/uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
