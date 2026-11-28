# ============================================================
# docker/jenkins/Dockerfile
# 独立的 API_TEST 专用 Jenkins（与 app-ui-test 无任何关联）
#
# 特性：
#   - 内置 docker CLI + compose（通过挂载宿主 docker.sock 驱动宿主机 Docker）
#   - 预装 pipeline / JUnit 插件
#   - 首次启动自动创建管理员与 API_TEST 流水线作业
# ============================================================

# ---------- 阶段 1：取 docker CLI / compose 二进制 ----------
FROM docker:cli AS dockercli

# ---------- 阶段 2：Jenkins ----------
FROM jenkins/jenkins:2.555.3-jdk21

USER root

# docker CLI + compose 插件（供流水线调用宿主机 Docker）
COPY --from=dockercli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=dockercli /usr/local/libexec/docker/cli-plugins/docker-compose \
     /usr/local/libexec/docker/cli-plugins/docker-compose
RUN chmod +x /usr/local/bin/docker /usr/local/libexec/docker/cli-plugins/docker-compose \
    && /usr/local/bin/docker --version

# 预装插件：plugins.lock 由已验证的插件清单生成，全部走清华镜像（国内加速）
#   workflow-aggregator：Pipeline
#   junit：测试结果展示
#   timestamper：构建日志时间戳
COPY docker/jenkins/plugins.lock /tmp/plugins.lock
RUN set -eux; \
    mkdir -p /usr/share/jenkins/ref/plugins; \
    while IFS='|' read -r name version url; do \
        name=$(printf '%s' "$name" | tr -d '\r'); \
        url=$(printf '%s' "$url" | tr -d '\r'); \
        case "$name" in ''|'#'*) continue ;; esac; \
        echo "fetching ${name}:${version}"; \
        curl -fsSL --retry 3 --connect-timeout 10 --max-time 300 "$url" \
             -o "/usr/share/jenkins/ref/plugins/${name}.jpi"; \
    done < /tmp/plugins.lock; \
    ls /usr/share/jenkins/ref/plugins | wc -l; \
    rm /tmp/plugins.lock

# ---------- Allure CLI（走阿里云 Maven 镜像，避免 GitHub 下载慢） ----------
ARG ALLURE_VERSION=2.29.0
RUN set -eux; \
    curl -fsSL --retry 3 --connect-timeout 10 --max-time 600 \
        "https://maven.aliyun.com/repository/public/io/qameta/allure/allure-commandline/${ALLURE_VERSION}/allure-commandline-${ALLURE_VERSION}.zip" \
        -o /tmp/allure.zip; \
    unzip -q /tmp/allure.zip -d /opt; \
    ln -sf /opt/allure-${ALLURE_VERSION}/bin/allure /usr/local/bin/allure; \
    rm -f /tmp/allure.zip; \
    allure --version

# 首次启动初始化脚本（创建管理员 + API_TEST 作业）
COPY docker/jenkins/init.groovy.d/ /usr/share/jenkins/ref/init.groovy.d/

# 流水线脚本随镜像提供，供初始化脚本读取
COPY ci/Jenkinsfile.compose /usr/share/jenkins/ref/api-test.jenkinsfile

USER jenkins
