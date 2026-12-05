# API_TEST Framework

企业级接口自动化测试框架（YAML 驱动）。用例只写 YAML，语法见 [docs/yaml-syntax.md](docs/yaml-syntax.md)。

## 环境准备

1. `pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple`
2. 复制 `.env.example` 为 `.env`，按需填写环境与凭据
3. 按环境修改 `config/env/<env>.yaml` 中的接口地址与账号

## 下载源约定（国内优先）

后续所有依赖/工具下载默认走国内镜像，避免境外源超时：

| 下载内容 | 默认源 | 覆盖方式 |
|---|---|---|
| Python 依赖 | 清华 PyPI（`pypi.tuna.tsinghua.edu.cn`） | `pip install -i <源>`；Docker 构建用 `--build-arg PIP_INDEX_URL=<源>` |
| Jenkins 插件 | 清华 Jenkins 镜像（`docker/jenkins/plugins.lock` 中逐条 URL） | 重新生成 lock 文件 |
| Allure CLI | 阿里云 Maven（`maven.aliyun.com`） | 修改 `docker/jenkins/Dockerfile` 的 `ALLURE_VERSION` 或 URL |
| Docker 基础镜像 | 本机 `registry-mirrors`（见 [docker/daemon.json.example](docker/daemon.json.example)） | 修改 Docker Desktop → Docker Engine 的 `registry-mirrors` |
| npm 包（如 `allure-commandline`） | npmmirror（`registry.npmmirror.com`） | `npm install --registry=<源>` |

> 例外：文档中出现的官方源地址仅作为排障/覆盖示例，不代表默认下载路径。

## 执行

```bash
# 全部用例
python run.py --env=test

# 只跑单接口用例（简写；等价于 --case-type=api）
python run.py api --env=test

# 只跑场景用例（简写；等价于 --case-type=scenario）
python run.py scenario --env=test

# 只跑单接口用例（完整写法，testcases/<module>/api/）
python run.py --env=test --case-type=api

# 只跑场景用例（完整写法，testcases/<module>/scenario/）
python run.py --env=test --case-type=scenario

# 指定接口或链路（按 YAML 文件名，支持逗号分隔与部分匹配）
python run.py --env=test --case=token_obtain
python run.py api --env=test --case=token_obtain,auth_me

# 组合筛选：电商模块下的认证域单接口用例
python run.py --env=test --module=ecommerce --case-type=api --case=auth
```

`api` / `scenario` / `single` 是位置参数的快捷写法，会被翻译成 `--case-type`；
YAML 的 `config.tags` 同时注册为 pytest marker，也可以用原生选择器：

```bash
pytest -m api                # 单接口用例
pytest -m "api and p0"       # 单接口 + P0
pytest -m "not scenario"     # 排除场景用例
```

筛选参数 `--module` / `--case-type` / `--case` 可叠加，详见 [docs/yaml-syntax.md](docs/yaml-syntax.md) 第八节。

CI 用 `--ci` 档位产出 Allure + JUnit 报告：

```bash
python run.py --ci --env=test --case-type=api \
    --report-dir=reports/allure-results-mr --junit-dir=reports/junit/mr
```

本地运行默认会写 Allure 原始结果并生成 HTML：

```bash
python run.py api --env=test
# 原始结果：reports/allure-results
# HTML 报告：reports/allure-report/index.html

python run.py api --no-allure-report   # 只跑用例，不生成 HTML
python run.py api --clean-reports      # 先清空上一次结果
```

> 需要本机有 `allure` 命令，或设置 `ALLURE_HOME`；`--ci` 模式不自动生成 HTML（由 Jenkins Allure 插件生成）。

本地与 CI 的完整参数、超时、退出码说明见 [docs/running.md](docs/running.md)。

## 框架单测

```bash
pytest tests -q      # 22 项，离线运行
```

## 新增用例

单接口用例、场景用例的目录、模板、校验与运行步骤见 [docs/adding-cases.md](docs/adding-cases.md)。

## 目录约定

```
testcases/<module>/
├── api/<业务域>/       # 单接口用例：一个文件只覆盖一个接口
└── scenario/           # 场景用例：跨接口的端到端链路（暂不分业务域）
```

## Jenkins 管理

独立 Jenkins（http://localhost:8081）与作业说明见 [docs/jenkins.md](docs/jenkins.md)。
