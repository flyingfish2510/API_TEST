# CI 集成指南

本框架提供四条 Jenkins 流水线，覆盖从 MR 门禁到发版、每日回归、生产巡检的完整场景。

## 一、流水线一览

| 文件 | 用途 | 触发 | 用例选择参数 |
|---|---|---|---|
| `ci/Jenkinsfile.mr` | Merge Request 冒烟门禁 | MR 创建/更新 | `SCOPE`（smoke/incremental/full）+ `CASE_TYPE` + `CASE` |
| `ci/Jenkinsfile.daily` | 每日全量回归 | cron `H 6 * * *` | `MODULE` + `CASE_TYPE` + `CASE` |
| `ci/Jenkinsfile.release` | 发版前置门禁 | 手动触发 | `CASE_TYPE` + `CASE`（内部再按 P0/P1 拆分） |
| `ci/Jenkinsfile.inspection` | 生产只读巡检 | cron `H/30 * * * *` | `SCOPE` + `CASE_TYPE` + `CASE`（默认 `api` + `auth_me`） |

## 二、运行时选择用例类型

四条流水线都提供同一组参数，在 Jenkins「Build with Parameters」里直接选：

| 参数 | 取值 | 说明 |
|---|---|---|
| `CASE_TYPE` | `all` / `api` / `scenario` | 全部 / 单接口用例 / 场景用例 |
| `CASE` | 接口或链路名，逗号分隔 | 精确到 YAML 文件名，支持部分匹配，如 `token_obtain,auth_me` |

它们最终翻译成 `run.py` 的 `--case-type` / `--case`（见 [running.md](running.md)），例如：

```bash
# 只跑单接口用例
python run.py --env=test --case-type=api

# 只跑 token_obtain 与 auth_me 两个接口
python run.py --env=test --case-type=api --case=token_obtain,auth_me

# 只跑场景用例
python run.py --env=test --case-type=scenario
```

留空 / 选 `all` 时不加筛选，行为与改造前一致。

MR 流水线的 `SCOPE` 与上述参数是「与」关系：先按 SCOPE 算范围（smoke 标签 / 增量文件 / 全量 smoke），再叠加 CASE_TYPE 与 CASE。

## 三、执行与报告链路

```
run.py --report-dir=<allure 结果目录> --junit-dir=<junit 目录>
        ↓  （pytest + allure-pytest / junitxml）
reports/allure-results*/  +  reports/junit/**/junit.xml
        ↓
scripts/quality_report.py      从 Allure 结果汇总 quality-report.json
        ↓
scripts/quality_gate.py        按 mode 套用 ci/quality-gate-rules.json 阈值
        ↓
scripts/baseline_compare.py    （仅 release）与上一次报告比较新增失败
```

- `quality_report.py`：读取 `*-result.json`，按 severity → P0~P3、epic → 模块汇总，输出含 `total/passed/failed/pass_rate_value/p0_*/p1_*/failed_cases` 的报告
- `quality_gate.py`：`--mode=mr|daily|release|inspection`，读 `--quality-report`，写出 `gate-result.json`，未通过时退出码 1
- `baseline_compare.py`：`--current` 与 `--baseline-dir` 中最新报告对比，输出 `new_failures`

## 四、所需 Jenkins 插件

- **Allure Jenkins Plugin** — 生成 Allure 报告
- **Copy Artifact Plugin** — 跨构建恢复 Allure history（**趋势图必需**）
- **JUnit Plugin** — 原生测试结果
- **Email Extension Plugin** — 邮件通知
- **GitLab Plugin**（可选）— MR 状态回写
- **Docker Pipeline** — 容器内执行

## 五、Allure 历史趋势（history）跨构建累积

Allure 的趋势/历史图依赖 `allure-results/history`。在干净的 agent / Docker 容器中工作区不持久，需要显式恢复。

流水线（mr / daily / release）做了两件事：

1. **构建开始时恢复**：`restoreAllureHistory()`（各 Jenkinsfile 末尾定义）从上一成功构建归档里拷贝 `history` 到结果目录
2. **构建结束时归档**：`archiveArtifacts` 归档 `reports/allure-report/history/**`

> `<REPORT_DIR>` 因流水线而异：mr=`reports/allure-results-mr`，daily=`reports/allure-results`，release=`reports/allure-results-release*`。

## 六、质量门禁与退出码

`scripts/quality_gate.py --mode=mr|daily|release|inspection` 套用 `ci/quality-gate-rules.json` 中的阈值（支持 `pass_rate_threshold` 与 `pass_rate` 两种写法）。退出码见 [exit-codes.md](exit-codes.md)。

| 模式 | 阈值要点 |
|---|---|
| `mr` | 整体 100%、P0 100%、零新增失败 |
| `daily` | 整体 95%、P0 100% |
| `release` | 整体 98%、P0 100%、P1 100%（严格）/90%（`FORCE_PASS_ON_WARN`） |
| `inspection` | 轻量汇总，不阻断（失败标 unstable） |

## 七、本地复现

```powershell
# 生成 Allure 报告 + 打开
.\scripts\run_with_allure.ps1 -Open

# 等价手动命令
python run.py --ci --report-dir=reports/allure-results --junit-dir=reports/junit
python scripts/quality_report.py --allure-dir=reports/allure-results --output=reports/artifacts/quality-report.json
python scripts/quality_gate.py --mode=daily --quality-report=reports/artifacts/quality-report.json
```

## 八、注意事项

- **Copy Artifact Plugin 权限**：若 Jenkins 有权限管控，需确保 Job 有 `CopyArtifact` 权限，否则 `copyArtifacts` 会抛异常（已被 try/catch 吞掉，只影响趋势图）
- **保留策略**：`buildDiscarder` 需保留足够多的历史构建（建议 `artifactNumToKeepStr >= 10`），否则 `lastSuccessful` 找不到带 history 的产物
- **并发**：daily/release 已 `disableConcurrentBuilds()`，保证 history 不被并发篡改
- **生产巡检**：`API_TEST_READONLY=true` 由 Jenkinsfile 注入，`EnvGuard` 会拦截写操作；账号需从 Credentials 映射到 `API_TEST_PROD_USERNAME/PASSWORD`
