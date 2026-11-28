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
| 访问地址 | http://127.0.0.1:8081（默认只绑本机；`JENKINS_BIND_IP=0.0.0.0` 可开放局域网） |
| 账号 | `admin`；新数据卷自动生成随机密码（见 `/var/jenkins_home/admin-initial-password.txt`），已有数据卷沿用原密码；`JENKINS_ADMIN_PASSWORD` 仅首次创建时生效；已有实例请在 Web UI 修改 |
| compose 项目 | `api-test-jenkins` |
| 数据卷 | `api-test-jenkins_jenkins_home` |

## 二、首次使用（登录 → Build with Parameters → 选参数 → Build）

1. **登录**：浏览器打开 http://localhost:8081 ，会先跳到 `Sign in` 页面（匿名用户没有读权限，这是预期行为；未登录时看不到运行入口也属正常）。
   - 账号 `admin`；密码见 `admin-initial-password.txt`（新实例）或原密码（已有实例）
   - 建议勾选 **Keep me signed in**，避免会话过期后又被重定向
2. **进入作业**：登录后打开 `API_TEST`（首页顶部也有「运行」链接）。
3. **点击 Build with Parameters**：位置在作业页左侧菜单（`Status` 下方、`Configure` 上方）。
   - 若窗口较窄，侧边栏会被收起/挪到页面下方，最大化窗口或向下滚动即可看到
   - 注意不要开到 8080（那是原有的 app-ui Jenkins，没有 `API_TEST`）
4. **选择参数**（点开即出现参数表单，构建尚未开始）：

   | 参数 | 默认 | 可选 |
   |---|---|---|
   | `ENV` | test | test / uat |
   | `CASE_TYPE` | all | all / api / scenario |
   | `CASE` | 空 | 如 `token_obtain,auth_me` |

5. **点页面底部 Build**：开始构建镜像并执行用例。
6. **查看结果**：
   - **Test Result**：JUnit 通过率 / 历史趋势
   - **Allure Report**：Allure 报告
   - **Build Artifacts**：`reports/**`（含 allure-results 原始数据）

> 常见现象对照：
> - 打开作业链接直接跳 `Sign in` → 未登录（登录后即可看到 Build with Parameters）
> - 左侧没有菜单 → 窗口太窄，侧边栏被收起，最大化或滚动页面
> - 页面上没有 `API_TEST` → 打开的是 8080 的 app-ui Jenkins，请改用 8081
> - 想要「点一下按钮就弹出参数框」：Jenkins 原生没有运行前弹窗，参数页就是运行前的选择界面；`Build Now` 的方式只能在构建启动后再在构建页选参数（已不采用）

## 三、作业与运行方式（作业参数）

首次启动自动创建**参数化流水线**作业 `API_TEST`（`docker/jenkins/init.groovy.d/01-api-test-setup.groovy`），参数：

| 参数 | 取值 | 说明 |
|---|---|---|
| `ENV` | `test` / `uat` | 执行环境 |
| `CASE_TYPE` | `all` / `api` / `scenario` | 全部 / 单接口 / 场景 |
| `CASE` | 接口或链路名，逗号分隔 | 精确到 YAML 文件名，可留空 |

流水线（`ci/Jenkinsfile.compose`）：

1. **Prepare**：清理 `/ci-artifacts/reports`，确认容器内 docker / compose 可用
2. **Build Runner Image**：按源码 hash 判断，未变化时跳过重建（变化时才 `docker compose build`）
3. **Framework Unit Tests**：在 runner 镜像内执行 `pytest tests -q`（框架自身单测，离线）
4. **Run Tests**：`docker compose run --rm -T -e CASE_TYPE=${params.CASE_TYPE} ... api-test`
5. **Post**：
   - `junit` 展示 `reports/junit/junit.xml`（通过率 / 趋势）
   - `allure` 生成并发布 Allure 报告（构建页「Allure Report」）
   - 归档 `reports/**`（含 `allure-results`）

API 触发（脚本/CI）：

```bash
curl -u 'admin:Tqh12!@rt12' -X POST \
  "http://localhost:8081/job/API_TEST/buildWithParameters?ENV=test&CASE_TYPE=api&CASE="
```

> Jenkins 开启了 CSRF，脚本 POST 需要带 `Jenkins-Crumb`（或用 API Token）。同理，Jenkins 原生没有「Build Now → 弹窗选参数」的能力；`Build with Parameters` 的参数页就是标准的运行前选择界面。
## 四、Allure 报告

| 组件 | 版本 / 来源 |
|---|---|
| 插件 `allure-jenkins-plugin` | 3.11.0（清华 Jenkins 插件镜像） |
| 插件依赖 `matrix-project`、`junit`、`structs`、`script-security` | 清华镜像，版本已在 `plugins.lock` 固定 |
| Allure CLI | 2.29.0，来自**阿里云 Maven 镜像**（`io.qameta.allure:allure-commandline`） |

Allure 工具在首次启动时由 init 脚本注册（名称 `allure`，home `/opt/allure-2.29.0`），流水线里以 `commandline: 'allure'` 引用。

> 若日志出现 `Can not find any allure commandline installation`，说明 Jenkins 全局工具里的 Allure 安装未注册：
> 检查 `docker/logs` 中是否有 `[init] Allure 命令行工具已配置`，或执行
> `docker exec api-test-jenkins cat /var/jenkins_home/init.groovy.d/01-api-test-setup.groovy` 确认脚本已更新。

## 五、国内镜像源

| 下载内容 | 使用的源 |
|---|---|
| Python 依赖（runner 镜像） | 清华 PyPI：`https://pypi.tuna.tsinghua.edu.cn/simple`（`docker/Dockerfile` 的 `PIP_INDEX_URL`） |
| Jenkins 插件 | 清华 Jenkins 插件镜像（`docker/jenkins/plugins.lock` 中每条 URL） |
| Allure CLI | 阿里云 Maven：`https://maven.aliyun.com/repository/public/...` |
| 基础镜像（python / jenkins / docker:cli） | 本机 Docker `registry-mirrors`（见 `docker/daemon.json.example`） |

实测：Jenkins 镜像完整重建（65 个插件 + Allure CLI）约 **44 秒**；此前走官方 `updates.jenkins.io` 单插件解析就超过 10 分钟。

`plugins.lock` 生成方式：读取插件 `.jpi` 的 `Short-Name` / `Plugin-Version`，拼清华镜像 URL 并逐条 HEAD 校验。新增插件时先解析依赖（满足既有版本即可，不必降级），再把新行追加到 lock。

## 六、隔离与目录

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

## 七、验证记录

| 构建 | 运行方式 | 结果 |
|---|---|---|
| #2~#4 | 作业参数（旧方式） | 3 passed / 1 passed |
| #5 | 作业参数 + Allure | FAILURE：Allure 插件找不到命令行（已修复） |
| #6~#7 | 作业参数 + Allure | SUCCESS：报告生成 |
| #11 | input 步骤（已改回参数化） | SUCCESS：3 passed，Allure 生成 |
| #15 | **Build with Parameters**：`test` / `api` / 空 | **SUCCESS**：3 passed，Allure 报告生成 |

构建页可见：**JUnit 通过率/趋势** + **Allure Report**（`/job/API_TEST/<build>/allure`）+ 归档的 `reports/**`。
