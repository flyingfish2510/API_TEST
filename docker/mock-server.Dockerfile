# ============================================================
# docker/mock-server.Dockerfile
# Mock Server 独立镜像
#
# 构建命令：
#   cd API_TEST
#   docker build -f docker/mock-server.Dockerfile -t api-test-mock:latest .
#
# 运行命令（单服务）：
#   docker run --rm -p 8788:8788 -p 8789:8789 api-test-mock:latest
#
# 运行命令（多规则）：
#   docker run --rm -p 8788:8788 -e MOCK_RULES="payment_gateway.json,sms_service.json" api-test-mock:latest
# ============================================================

# ---------- 基础镜像 ----------
FROM python:3.11-slim AS base

# ---------- 元数据 ----------
LABEL maintainer="QA Team <qa@yourcompany.com>" \
      framework="API_TEST" \
      component="mock-server" \
      version="1.0.0" \
      description="API_TEST 独立 Mock 服务（模拟第三方依赖）"

# ---------- 环境变量 ----------
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TZ=Asia/Shanghai \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    APP_HOME=/app \
    MOCK_RULES_DIR=/app/data/mocks \
    MOCK_HOST=0.0.0.0 \
    MOCK_PORT=8788 \
    MOCK_RULES=""

# ---------- 系统依赖（python:3.11-slim 已自带 tzdata/ca-certificates）----------
RUN ln -sf /usr/share/zoneinfo/${TZ} /etc/localtime; \
    echo ${TZ} > /etc/timezone

# ---------- 工作目录 ----------
WORKDIR ${APP_HOME}

# ---------- 1. 安装依赖（core 包会带入 engine 等模块，直接装全量依赖）----------
COPY requirements.txt requirements.lock ./
ARG PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
RUN pip install --no-cache-dir -i ${PIP_INDEX_URL} -r requirements.lock

# ---------- 2. 复制框架代码 ----------
# 说明：core/__init__.py 会导入 engine 等子包，因此这里整包复制，
#       避免「只复制 core.mock 导致 ModuleNotFoundError」。
COPY core/ ./core/
COPY common/ ./common/
COPY config/ ./config/

# Mock 规则文件
COPY data/mocks/ ./data/mocks/

# ---------- 3. 创建非 root 用户 ----------
RUN set -eux; \
    groupadd -r mockuser && useradd -r -g mockuser -d ${APP_HOME} mockuser; \
    chown -R mockuser:mockuser ${APP_HOME}

USER mockuser

# ---------- 4. 暴露 Mock 端口 ----------
# 8788 = Mock 规则 1
# 8789 = Mock 规则 2
EXPOSE 8788 8789

# ---------- 5. 健康检查 ----------
HEALTHCHECK --interval=10s --timeout=5s --start-period=5s --retries=3 \
    CMD python -c "import sys, urllib.request; \
        urllib.request.urlopen('http://127.0.0.1:${MOCK_PORT}/health', timeout=3); \
        sys.exit(0)" \
    || exit 1

# ---------- 6. 启动命令 ----------
# 用 -c 调用 main()，避免 python -m 触发 core/mock/__init__ 的重复导入告警
CMD python -c "import sys; from core.mock.mock_server import main; sys.exit(main())" \
    --host=${MOCK_HOST} --port=${MOCK_PORT}