# ============================================================
# docker/Dockerfile
# API_TEST 测试执行器镜像
#
# 构建命令：
#   cd API_TEST
#   docker build -f docker/Dockerfile -t api-test-runner:latest .
#
# 运行命令：
#   docker run --rm -v $(pwd)/reports:/app/reports api-test-runner:latest
# ============================================================

# ---------- 基础镜像 ----------
FROM python:3.11-slim AS base

# ---------- 元数据 ----------
ARG BUILD_HASH=dev
LABEL maintainer="QA Team <qa@yourcompany.com>" \
      framework="API_TEST" \
      version="1.0.0" \
      description="API_TEST 企业级接口自动化测试执行器" \
      build-hash="${BUILD_HASH}"

# ---------- 环境变量 ----------
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TZ=Asia/Shanghai \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    APP_HOME=/app

# ---------- 系统依赖 ----------
# python:3.11-slim 已自带 ca-certificates / tzdata，测试执行器无需额外 apt 包，
# 时区仅靠 TZ 环境变量即可（避免构建期访问 debian 源，显著加速构建）。
# 说明：镜像内只生成 allure-results（allure-pytest），
#       HTML 报告由 Jenkins Allure 插件或宿主机 allure CLI 生成。

# ---------- 工作目录 ----------
WORKDIR ${APP_HOME}

# ---------- 1. 先复制依赖清单（利用缓存）----------
COPY requirements.txt requirements.lock ./

# ---------- 2. 安装 Python 依赖（依赖层，缓存命中率高）----------
# 默认使用清华镜像加速；如需官方源：--build-arg PIP_INDEX_URL=https://pypi.org/simple
ARG PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
RUN pip install --no-cache-dir -i ${PIP_INDEX_URL} -r requirements.lock

# ---------- 3. 创建运行时目录（在 .dockerignore 中被排除，但这里需要预建）----------
RUN mkdir -p \
    reports/allure-results \
    reports/allure-report \
    reports/junit \
    reports/logs \
    reports/artifacts \
    data/snapshots

# ---------- 4. 复制项目代码（代码层，每次变更都重新执行）----------
# 注意：.dockerignore 会自动排除 .git / .env / reports/* 等
COPY . .

# ---------- 5. 创建非 root 用户（安全）----------
RUN set -eux; \
    groupadd -r testuser && useradd -r -g testuser -d ${APP_HOME} testuser; \
    chown -R testuser:testuser ${APP_HOME}

USER testuser

# ---------- 健康检查 ----------
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD python -c "import sys; sys.exit(0)"

# ---------- 默认命令 ----------
# 可通过 docker run / docker compose 覆盖，例如：
#   docker run --rm api-test-runner python run.py api --env=test
#   docker run --rm api-test-runner python run.py --ci --case-type=scenario
CMD ["python", "run.py", "--ci"]