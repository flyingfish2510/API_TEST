# 运行指南：本地与 CI

同一套用例、同一个入口 `run.py`，靠参数区分「本地快速反馈」和「CI 全量归档」。

## 一、两种档位

| | 本地开发 | CI 流水线 |
|---|---|---|
| 入口 | `python run.py ...` | `python run.py --ci ...` |
| 产物 | Allure 结果（`reports/allure-results`） | Allure 结果 + JUnit XML（`reports/junit/junit.xml`） |
| 输出 | 控制台明细，便于调试 | 安静模式（`-q`），结果交给报告 |
| 筛选 | 目录 / 简写 / marker / `-k` | 目录 / `--case-type` / `--case` / `--tag` / `--case-files` |
| 超时 | 按需 | 必须设置，防止挂死 |
| 环境 | `--env=local` / `test` | `--env=test` / `uat`（`prod` 仅只读巡检） |
| 退出码 | 同上，便于本地判断 | 0/1/2/3/4，供质量门禁判定 |

## 二、本地

```bash
# 全部用例
python run.py --env=test

# 只跑单接口用例（两种写法等价）
python run.py api --env=test
python run.py -m api --env=test

# 只跑场景用例
python run.py scenario --env=test

# 指定接口 / 组合筛选
python run.py api --case=token_obtain
python run.py -m "api and p0"
python run.py --module=ecommerce --case=api

# 调试：遇错即停、详细输出、单进程
python run.py api --case=token_obtain -x -v -s
```

本地建议：
- 调试时不要开 `--workers>1`，xdist 子进程会打断断点
- 只想确认筛选/收集是否正确，加 `--collect-only`
- 地址临时切换用 `.env` 的 `API_TEST_TEST_API_BASE_URL`，不必改 YAML

## 三、CI

```bash
python run.py --ci \
    --env=test \
    --module=ecommerce \
    --case-type=api \
    --workers=4 \
    --retry=2 \
    --timeout-per-case=60 \
    --timeout-total=900 \
    --report-dir=reports/allure-results-mr \
    --junit-dir=reports/junit/mr
```

`--ci` 会自动补齐：

- `--alluredir=reports/allure-results`（可被 `--report-dir` 覆盖）
- `--junitxml=reports/junit/junit.xml`（可被 `--junit-dir` 覆盖）
- `-q`

分片/增量场景则用 `--case-files`：

```bash
python run.py --ci --case-files=testcases/ecommerce/api/auth/token_obtain.yaml,testcases/ecommerce/scenario/auth_flow_e2e.yaml
```

Jenkins 侧通过 `CASE_TYPE` / `CASE` 参数选择类型，参数说明与流水线结构见 [ci-integration.md](ci-integration.md)。

## 四、参数映射（兼容 Jenkinsfile 里的老写法）

| 传入参数 | 实际展开 |
|---|---|
| `--ci` | `--alluredir=reports/allure-results --junitxml=reports/junit/junit.xml -q` |
| `--report-dir=DIR` | `--alluredir=DIR` |
| `--junit-dir=DIR` | `--junitxml=DIR/junit.xml`（自动建目录） |
| `--tag=a,b` | `-m "a or b"`（tag 即 YAML `config.tags`，已注册为 marker） |
| `--case-files=a,b` | 作为 pytest 目标文件 |
| `--timeout-per-case=N` | `--timeout=N`（pytest-timeout，逐用例超时） |
| `--timeout-total=N` | 会话总时长看护（`pytest_runtest_setup` 检查，超时退出码 1） |

> `--tag` 与显式 `-m` 同时出现时会合并为 `(原表达式) and (tag 表达式)`。

本地 Allure HTML（无需 Jenkins）：

```bash
# 本地默认：跑完自动生成到 reports/allure-report
python run.py api

# 指定输出目录，并先清空上一次的结果/JUnit
python run.py api --allure-report=reports/allure-report --clean-reports

# 只跑用例，不生成 HTML（CI 或快速调试）
python run.py api --no-allure-report
```

- 本地默认自动生成；`--ci` 模式不自动生成（由 Jenkins Allure 插件生成）
- 需要本机已安装 `allure` 命令（在 PATH 中），或设置 `ALLURE_HOME` 指向 Allure 解压目录
- 报告生成失败不会改变用例退出码，只打印 WARN
- `--clean-reports` 只清理 `reports/allure-results` 与 `reports/junit`，不删用例与日志

## 五、退出码

| 码 | 含义 | CI 动作 |
|---|---|---|
| 0 | 全部通过 | 放行 |
| 1 | 断言失败 / 会话超时 | 阻断合并，提单 |
| 2 | 参数或配置错误（含筛选零命中） | 修正流水线参数 |
| 3 | 环境不可达 | 告警/重试 |
| 4 | 安全拦截（生产写操作被拦）或非法参数 | 检查用例与安全配置 |

详见 [exit-codes.md](exit-codes.md)。

## 六、注意

- `run.py` 对用例执行默认追加 `--alluredir=reports/allure-results`（`--report-dir` / `--ci` 可覆盖）；直接用 `pytest testcases` 不会生成 Allure 结果。
- CI 上先跑 `scripts/health_check.py` 探活，再执行用例，可区分「环境不可达(3)」与「业务失败(1)」。
- 生产巡检必须带 `--readonly`，并确保 `config/env/prod.yaml` 的只读白名单覆盖所用接口。

## 七、Docker 运行

镜像里已包含解释器、依赖、Allure/JUnit 报告能力，可直接在容器内跑同一套用例。

```bash
# 1. 构建镜像（首次约 3-5 分钟）
docker compose -f docker/docker-compose.yml build api-test

# 2. 跑全部用例
docker compose -f docker/docker-compose.yml run --rm api-test

# 3. 选择用例类型 / 接口（覆盖 compose 里的环境变量）
docker compose -f docker/docker-compose.yml run --rm -e CASE_TYPE=api api-test
docker compose -f docker/docker-compose.yml run --rm -e CASE_TYPE=scenario api-test
docker compose -f docker/docker-compose.yml run --rm -e CASE_TYPE=api -e CASE=token_obtain,auth_me api-test

# 4. 切换环境或被测服务地址
docker compose -f docker/docker-compose.yml run --rm -e API_TEST_ENV=uat api-test
docker compose -f docker/docker-compose.yml run --rm \
    -e API_TEST_TEST_API_BASE_URL=http://10.0.0.5:8000 api-test
```

被测服务在宿主机上时，compose 默认使用 **host 网络**（容器内 `127.0.0.1` 即宿主机）。
这样可避免被测服务（如 Django）因 `Host: host.docker.internal` 不在 `ALLOWED_HOSTS` 中而返回 400。
用例、数据、报告通过 volume 挂载：改 YAML 不用重建镜像，报告直接落到宿主 `reports/`。

若被测服务在远程或 compose 内（需要按服务名访问），改回 bridge 网络即可：

```bash
# 去掉 docker-compose.yml 中 api-test 的 network_mode: host，恢复 networks: [api-test-net]
docker compose -f docker/docker-compose.yml run --rm \
    -e API_TEST_TEST_API_BASE_URL=http://10.0.0.5:8000 api-test
```

需要基础设施或 Mock 时按 profile 启动：

```bash
docker compose -f docker/docker-compose.yml --profile infra up -d mysql redis
docker compose -f docker/docker-compose.yml --profile mock up -d mock-server
```

纯 `docker run` 等价用法：

```bash
# host 网络（推荐，宿主机 8000 有服务时开箱即用）
docker run --rm --network host \
    -e API_TEST_TEST_API_BASE_URL=http://127.0.0.1:8000 \
    -v "$PWD/reports:/app/reports" \
    api-test-runner:latest python run.py --ci --case-type=api

# bridge 网络（被测服务允许 host.docker.internal 时）
docker run --rm --add-host host.docker.internal:host-gateway \
    -e API_TEST_TEST_API_BASE_URL=http://host.docker.internal:8000 \
    api-test-runner:latest python run.py --ci --case-type=api
```

### 构建加速（国内镜像源）

镜像构建只依赖两类下载，均已默认走国内源：

| 下载内容 | 默认源 | 调整方式 |
|---|---|---|
| Python 依赖 | 清华 PyPI 镜像 | `--build-arg PIP_INDEX_URL=https://pypi.org/simple` 可切回官方 |
| 基础镜像 `python:3.11-slim` | 走本机 Docker registry 配置 | 见下方 `registry-mirrors` |

Docker 拉取镜像慢时，给 Docker 配镜像加速（`docker/daemon.json.example`）：

```jsonc
{
  "registry-mirrors": [
    "https://docker.m.daocloud.io",
    "https://docker.1ms.run",
    "https://hub.rat.dev"
  ]
}
```

- Docker Desktop：Settings → Docker Engine 粘贴上述内容 → Apply & Restart
- Linux：写入 `/etc/docker/daemon.json` → `sudo systemctl restart docker`
- 校验：`docker info | grep -A3 "Registry Mirrors"`

镜像刻意不安装 Allure CLI / JRE（避免构建期从 GitHub 下载），HTML 报告由 Jenkins Allure 插件或宿主机 `allure` 命令生成。
实测：首次构建约 1 分钟（其中 pip 约 30 秒），依赖层命中缓存后重建 < 20 秒。

