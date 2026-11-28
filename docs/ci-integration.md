# CI 集成指南

当前 API_TEST 只保留**一条** Jenkins 流水线：`ci/Jenkinsfile.compose`，由独立 Jenkins（8081）驱动，构建与执行都在 Docker 里完成。Jenkins 的启动、作业参数与报告查看见 [jenkins.md](jenkins.md)。

> 旧的 `Jenkinsfile.mr` / `daily` / `release` / `inspection` 模板已删除，避免与主流水线重复维护；需要 MR/定时/巡检时，直接用主流水线的 `CASE_TYPE` + `CASE` 参数或新增一条基于 `Jenkinsfile.compose` 的 Job 即可。

## 一、主流水线

`ci/Jenkinsfile.compose`：

| 阶段 | 动作 |
|---|---|
| Prepare | 清理 `/ci-artifacts/reports`，检查 docker / compose |
| Build Runner Image | 按源码 hash 判断，未变化时跳过；变化时 `docker compose build`（国内源） |
| Framework Unit Tests | runner 镜像内 `pytest tests -q`（16 项，离线） |
| Run Tests | `docker compose run --rm -T -e CASE_TYPE=... -e CASE=... api-test` |
| Post | JUnit + Allure 发布，归档 `reports/**` |

参数：

| 参数 | 取值 | 说明 |
|---|---|---|
| `ENV` | `test` / `uat` | 执行环境 |
| `CASE_TYPE` | `all` / `api` / `scenario` | 全部 / 单接口 / 场景 |
| `CASE` | 接口或链路名，逗号分隔 | 匹配 YAML 文件名，可留空 |

## 二、报告与质量门禁脚本

Jenkins 之外，以下脚本可在任意 CI（GitLab CI、GitHub Actions、本地）单独调用：

| 脚本 | 作用 |
|---|---|
| `scripts/dry_run.py` | YAML 静态预检（模块不存在时退出码 2） |
| `scripts/quality_report.py` | 从 Allure 结果生成 `quality-report.json` |
| `scripts/quality_gate.py` | 按 `ci/quality-gate-rules.json` 判定通过/失败 |
| `scripts/baseline_compare.py` | 与基线报告对比（新增失败/修复） |
| `scripts/incremental_plan.py` | 生成增量执行计划 |
| `scripts/health_check.py` | 服务健康检查（就绪等待） |
| `scripts/clean_reports.py` | 清理历史报告目录 |

典型门禁链：

```bash
python scripts/quality_report.py --allure-dir=reports/allure-results --output=reports/quality-report.json
python scripts/quality_gate.py --mode=mr --quality-report=reports/quality-report.json
python scripts/baseline_compare.py --current=reports/quality-report.json --baseline=reports/baseline.json
```

`quality_gate.py` 模式：`mr` / `daily` / `release` / `inspection`，规则见 `ci/quality-gate-rules.json`。

## 三、本地复现 CI 命令

```bash
# 框架单测
pytest tests -q

# 预检
python scripts/dry_run.py --module=ecommerce

# 与 Jenkins 等价的执行（--ci 产出 Allure + JUnit）
python run.py --ci --env=test --case-type=api \
    --report-dir=reports/allure-results --junit-dir=reports/junit
```

退出码约定见 [exit-codes.md](exit-codes.md)。

## 四、下载源

CI 与本地构建均使用国内镜像：Python 依赖走清华 PyPI（`requirements.lock` 锁定），Jenkins 插件走清华 Jenkins 镜像，Allure CLI 走阿里云 Maven，基础镜像走本机 registry-mirrors。详见 [jenkins.md](jenkins.md) 的「国内镜像源」。
