# YAML 用例语法

本框架以 YAML 为一等公民，测试人员**只写 YAML、不写代码**。一个用例文件是「YAML 列表」，每个元素只能是 `config` / `setup` / `test` / `teardown` 之一。

> 新增用例的完整步骤（目录、模板、校验、运行）见 [adding-cases.md](adding-cases.md)。

## 一、基本结构

```yaml
- config:                 # 可选，建议放第一个
    name: "电商-认证-获取Token"
    priority: "P0"        # P0 / P1 / P2 / P3
    tags: ["smoke", "auth", "p0", "ecommerce"]

- setup:                  # 前置准备（可选，可多个）
    - include: "auth_login.yaml"      # 复用公共片段（data/fragments/auth_login.yaml）
    - test:
        name: "[前置] 生成测试数据"
        variables:                      # 直接注入上下文变量（造数）
          test_username: "{{faker.unique_user_name}}"
          test_phone: "{{faker.unique_phone}}"

- test:                   # 主测试步骤（至少 1 个）
    name: "场景1 正确账号密码换取 Token"
    request:
      method: POST
      url: "{{env.api.base_url}}{{env.api.prefix}}/auth/token/"   # 地址取自 config/env/<env>.yaml
      json:
        username: "{{env.accounts.admin.username}}"
        password: "{{env.accounts.admin.password}}"
    extract:              # 从响应中提取变量
      bearerToken: "$.access"
    validate:             # 断言列表
      - eq: ["status_code", 200]
      - not_null: ["$.access"]
      - not_null: ["$.refresh"]
      - schema: "auth/token_obtain.json"     # 契约校验（data/schemas/auth/）

- teardown:               # 后置清理（可选；失败不影响用例结果）
    - test:
        name: "[清理] 删除测试数据"
        request: { method: DELETE, url: "{{env.api.base_url}}{{env.api.prefix}}/orders/{{order_id}}/" }
```

## 二、变量语法 `{{...}}`

| 命名空间 | 示例 | 说明 |
|---|---|---|
| `env.` | `{{env.accounts.admin.username}}` | 读取环境配置 |
| `context.` | `{{context.login_token}}` | 读取上下文（含 setup 提取/注入的变量） |
| `faker.` | `{{faker.unique_user_name}}` | 生成测试数据 |
| `time.` | `{{time.offset_days(365)}}` | 时间偏移 |
| `crypto.` | `{{crypto.md5('xxx')}}` | 加密（md5/aes/base64） |
| `random.` | `{{random.int(1, 100)}}` | 随机数 |
| `jsonpath.` | `{{jsonpath.last('$.data.id')}}` | 从上一次响应提取 |

> **整串单占位符**会保留原始类型（`"{{...}}"` 返回 int/dict 而非字符串）。

> `teardown` 中单步清理失败默认**继续执行后续清理**（`cleanup.continue_on_error: true`），失败信息写入日志与 Allure；设为 `false` 则恢复遇错即停。

### 无命名空间
直接写 `{{token}}` 等价于读取上下文变量，例如 setup 中 `variables` 注入的 `test_username`。

## 三、`extract` 提取

```yaml
extract:
  # 简写：JSONPath
  order_no: "$.orderNumber"

  # 简写：纯占位符 → 直接取值（不查响应）
  biz_id: "{{faker.uuid}}"

  # 完整写法
  token:
    source: "json"          # json / regex / header / cookie
    path: "$.token"

  raw:
    source: "regex"
    pattern: '"phone":\s*"(\d+)"'
    group: 1

  sid:
    source: "cookie"
    name: "JSESSIONID"
```

## 四、`variables` 直接注入（造数最佳实践）

不想发请求、只想生成数据供后续步骤复用时，用 `variables`：

```yaml
- test:
    name: "[前置] 生成唯一测试数据"
    variables:
      test_username: "{{faker.unique_user_name}}"
      test_password: "{{faker.password}}"
      test_phone: "{{faker.unique_phone}}"
      test_dates: "{{time.offset_days(365)}}"
```

> 注意：不要用「发一个 `/api/health` 再 extract 变量」的写法——`extract` 是「从响应里抽取」，而造数应使用 `variables`。

## 五、断言类型（`validate`）

| 断言 | 写法 | 说明 |
|---|---|---|
| `status_code` | `["status_code", 200]` / `[200]` | HTTP 状态码 |
| `eq` | `["$.error", 200]` | JSONPath 精确相等 |
| `not_eq` | `["$.msg_code", 200]` | 不相等（验证异常场景） |
| `contains` | `["$.msg", "成功"]` | 包含子串 |
| `not_contains` | `["$.msg", "错误"]` | 不包含子串 |
| `exists` / `not_null` | `["$.token"]` | 字段存在且非空 |
| `schema` | `"auth/token_obtain.json"` | JSON Schema 契约校验 |
| `max_time` / `p95` | `[800]` | 性能阈值（ms） |
| `db_eq` | `["SELECT ...", "PAID"]` | 数据库断言 |

## 六、`include` 片段复用

公共步骤放在 `data/fragments/` 或用例同目录，通过 `include` 引用：

```yaml
- setup:
    - include: "auth_login.yaml"
```

## 七、目录约定

```
testcases/
├── ecommerce/                # 电商模块（模块名）
│   ├── api/                  # 单接口用例：一个文件只覆盖一个接口
│   │   └── auth/             # 业务域：认证
│   │       ├── token_obtain.yaml
│   │       ├── token_refresh.yaml
│   │       └── auth_me.yaml
│   └── scenario/             # 场景用例：跨接口的端到端链路（暂不分业务域）
│       └── auth_flow_e2e.yaml
└── <module>/                 # 其他业务模块（同构：api/ + scenario/）
    ├── api/
    └── scenario/
```

层级约定：

- 模块目录（如 `ecommerce/`）的下一层固定为 `api/`（单接口）或 `scenario/`（场景链路）；
- `api/` 下按业务域分目录（如 `auth/`，后续可扩展 `cart/`、`order/`），业务域下才是用例文件；
- `scenario/` 下**暂不分业务域**，链路文件直接平铺；链路数量多到需要归类时再引入业务域层级。

两类用例**分目录管理，不混放**：

| 目录 | 定位 | 组织方式 | 参考标签 |
|---|---|---|---|
| `api/` | 单接口契约、参数校验、鉴权、边界、性能 | 一个文件 = 一个接口，文件内按场景排列 | `api` |
| `scenario/` | 多接口串联的业务闭环 | 一个文件 = 一条业务链路 | `scenario`、`e2e` |

> 模块名由 `testcases/<module>/` 路径自动推断，用于 `--module` 过滤与按模块统计；
> `api/` 与 `scenario/` 是模块下的第一层分类，可用路径直接执行，也可用下一节的参数筛选。
> `api` / `scenario` 同时写进 `config.tags`，会作为 Allure 标签输出，便于报告按类型统计。

## 八、运行时选择用例

`testcases/conftest.py` 提供三个可叠加（「与」关系）的筛选参数，`pytest` 与 `run.py` 通用：

| 参数 | 取值 | 说明 |
|---|---|---|
| `--module` | 模块目录名，如 `ecommerce` | 只跑指定模块 |
| `--case-type` | `api` / `single` / `scenario` / `all` | 只跑单接口用例 / 场景用例；默认 `all` |
| `--case` | 接口或链路名，逗号分隔 | 按 YAML 文件名匹配，支持部分匹配，如 `token_obtain,auth_me` |

`run.py` 还支持位置参数简写：`python run.py api`、`python run.py scenario`（等价于传 `--case-type=api|scenario`）。

此外，YAML 的 `config.tags` 会**自动注册为同名 pytest marker**，因此也能用 pytest 原生选择器（支持布尔组合，可与 `-k` / `--lf` 叠加）：

```bash
pytest -m api                     # 单接口用例
pytest -m scenario                # 场景用例
pytest -m "api and p0"            # 单接口里的 P0
pytest -m "not scenario"          # 排除场景用例
pytest -m api -k token            # marker + 名称双重过滤
```

> marker 名即 `config.tags` 中的值（`api` / `scenario` / `p0` / `smoke` / `auth` …），
> 未出现过的标签会被 `--strict-markers` 拒绝（退出码 4），可避免拼写错误静默选中 0 条。

```bash
# 只跑单接口用例（简写）
python run.py api --env=test

# 只跑场景用例
python run.py --env=test --case-type=scenario

# 只跑单接口用例
python run.py --env=test --case-type=api

# 指定接口（精确到文件：token_obtain）
python run.py --env=test --case=token_obtain

# 指定多个接口（逗号分隔）
python run.py --env=test --case=token_obtain,auth_me

# 部分匹配 + 限定类型（token 会命中 token_obtain / token_refresh）
python run.py --env=test --case-type=api --case=token

# 组合：电商模块下的场景用例
python run.py --env=test --module=ecommerce --case-type=scenario
```

> 筛选后若**没有任何用例命中**，会以退出码 `2`（框架/配置错误）中断并打印命中的筛选条件，
> 避免 CI 出现「0 用例却全绿」。参数取值非法（如 `--case-type=bogus`）由 pytest 以退出码 `4` 拒绝。
