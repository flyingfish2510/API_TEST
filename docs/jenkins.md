# Jenkins 管理（Docker）

为 API_TEST 单独提供一套 Jenkins，**与机器上已有的 `app-ui-test` 完全隔离**（独立 compose 项目、容器、数据卷、端口）。

## 一、启动 / 停止

```powershell
# 首次构建并启动（镜像约 1 GB，插件与 Allure CLI 已预装）
docker compose -f docker/jenkins/docker-compose.yml up -d --build

# 日常启停
docker compose -f docker/jenkins/docker-compose.yml stop
docker compose -f docker/jenkins/docker-compose.yml start

# 停止并删除容器（保留 Jenkins 数据卷）
docker compose -f docker/jenkins/docker-compose.yml down

# 彻底重置（连 Jenkins 数据一起删）
docker compose -f docker/jenkins/docker-compose.yml down -v
```

| 项 | 值 |
|---|---|
| 访问地址 | http://localhost:8081 |
| 账号 | `admin` / `ChangeMe_123`（compose 里 `JENKINS_ADMIN_PASSWORD` 可改） |
| compose 项目 | `api-test-jenkins` |
| 数据卷 | `api-test-jenkins_jenkins_home` |

## 二、作业与参数

首次启动自动创建流水线作业 `API_TEST`（`docker/jenkins/init.groovy.d/01-api-test-setup.groovy`），参数：

| 参数 | 取值 | 说明 |
|---|---|---|
| `ENV` | `test` / `uat` | 执行环境 |
| `CASE_TYPE` | `all` / `api` / `scenario` | 全部 / 单接口 / 场景 |
| `CASE` | 接口或链路名，逗号分隔 | 精确到 YAML 文件名，可留空 |

流水线（`ci/Jenkinsfile.compose`）：

1. **Prepare**：清理 `/ci-artifacts/reports`，确认容器内 docker / compose 可用
2. **Build Runner Image**：`docker compose build api-test`
3. **Run Tests**：`docker compose run --rm -T -e CASE_TYPE=... api-test`
4. **Post**：
   - `junit` 展示 `reports/junit/junit.xml`（通过率 / 趋势）
   - `allure` 生成并发布 Allure 报告（构建页「Allure Report」）
   - 归档 `reports/**`（含 `allure-results`）

## 三、Allure 报告

| 组件 | 版本 / 来源 |
|---|---|
| 插件 `allure-jenkins-plugin` | 2.30.2（清华 Jenkins 插件镜像） |
| 插件依赖 `matrix-project`、`junit`、`structs`、`script-security` | 清华镜像，版本已在 `plugins.lock` 固定 |
| Allure CLI | 2.29.0，来自**阿里云 Maven 镜像**（`io.qameta.allure:allure-commandline`） |

Allure 工具在首次启动时由 init 脚本注册（名称 `allure`，home `/opt/allure-2.29.0`），流水线里以 `commandline: 'allure'` 引用。

> 若日志出现 `Can not find any allure commandline installation`，说明 Jenkins 全局工具里的 Allure 安装未注册：
> 检查 `docker/logs` 中是否有 `[init] Allure 命令行工具已配置`，或执行
> `docker exec api-test-jenkins cat /var/jenkins_home/init.groovy.d/01-api-test-setup.groovy` 确认脚本已更新。

## 四、国内镜像源

| 下载内容 | 使用的源 |
|---|---|
| Python 依赖（runner 镜像） | 清华 PyPI：`https://pypi.tuna.tsinghua.edu.cn/simple`（`docker/Dockerfile` 的 `PIP_INDEX_URL`） |
| Jenkins 插件 | 清华 Jenkins 插件镜像（`docker/jenkins/plugins.lock` 中每条 URL） |
| Allure CLI | 阿里云 Maven：`https://maven.aliyun.com/repository/public/...` |
| 基础镜像（python / jenkins / docker:cli） | 本机 Docker `registry-mirrors`（见 `docker/daemon.json.example`） |

实测：Jenkins 镜像完整重建（65 个插件 + Allure CLI）约 **44 秒**；此前走官方 `updates.jenkins.io` 单插件解析就超过 10 分钟。

`plugins.lock` 生成方式：读取插件 `.jpi` 的 `Short-Name` / `Plugin-Version`，拼清华镜像 URL 并逐条 HEAD 校验。新增插件时先解析依赖（满足既有版本即可，不必降级），再把新行追加到 lock。

## 五、隔离与目录

| 维度 | API_TEST Jenkins | 机器上原有 Jenkins（app-ui-test） |
|---|---|---|
| 容器 | `api-test-jenkins` | `app-ui-jenkins` |
| 端口 | 8081 | 8080 |
| 数据卷 | `api-test-jenkins_jenkins_home` | `app-ui-test_jenkins_home` |
| 挂载 | 本项目、`CI_ARTIFACTS`、宿主 docker.sock | 其自身项目 |

API_TEST Jenkins 内通过宿主 `docker.sock` 驱动宿主机 Docker；compose 的 bind mount 使用宿主机路径（`HOST_PROJECT_DIR` / `HOST_ARTIFACT_DIR`），由 `docker/docker-compose.jenkins.yml` 覆盖。

```
API_TEST/                     宿主 D:\DeepSeekTest\API_TEST
├── docker/jenkins/
│   ├── Dockerfile             Jenkins 镜像（docker CLI + compose + 插件 + Allure CLI）
│   ├── docker-compose.yml     独立项目 api-test-jenkins
│   ├── plugins.lock           插件清单（清华镜像 URL）
│   └── init.groovy.d/         首启初始化（管理员 + API_TEST 作业 + Allure 工具）
├── ci/Jenkinsfile.compose     流水线脚本
└── docker/docker-compose.jenkins.yml   Jenkins 场景的卷/用户覆盖

D:\DeepSeekTest\CI_ARTIFACTS\reports   测试产物（Jenkins 挂载为 /ci-artifacts）
```

## 六、验证记录

| 构建 | 参数 | 结果 |
|---|---|---|
| #2 | `CASE_TYPE=api` | 3 passed；JUnit 3 passed / 0 failed |
| #3 | `CASE_TYPE=api`（国内源重建镜像） | SUCCESS |
| #4 | `CASE_TYPE=scenario` | 1 passed |
| #5 | `CASE_TYPE=api` | FAILURE：Allure 插件找不到命令行（已修复） |
| #6 | `CASE_TYPE=api` | SUCCESS：3 passed，Allure 报告生成（约 3.2 MB） |
| #7 | `CASE_TYPE=scenario` | SUCCESS：1 passed，Allure 报告生成 |

构建页可见：**JUnit 通过率/趋势** + **Allure Report**（`/job/API_TEST/<build>/allure`）+ 归档的 `reports/**`。
