# 新增用例指南（单接口 / 场景）

本文说明如何为**新接口**新增「单接口用例」和「场景用例」。框架会自动发现 YAML，无需修改 `conftest.py`、`run.py` 或 `Jenkinsfile`。

## 一、先选类型

| 类型 | 适用场景 | 目录 | 一个文件代表 |
|---|---|---|---|
| 单接口用例 | 接口契约、参数校验、鉴权、边界、性能 | `testcases/<module>/api/<业务域>/` | 一个接口 |
| 场景用例 | 多接口串联的业务闭环 | `testcases/<module>/scenario/` | 一条链路 |

两类用例**分目录管理，不混放**。模块名（如 `ecommerce`）由路径自动推断，供 `--module` 过滤。

---

## 二、新增单接口用例

### 1. 确定路径与文件名

```text
testcases/ecommerce/api/product/product_list.yaml
                   └─module  └api └业务域  └接口名（--case 匹配依据）
```

- 业务域不存在就新建目录，如 `product/`、`cart/`、`order/`
- 文件名用接口语义命名，后续 `--case=product_list` 按文件名匹配
- 一个接口一个 YAML，文件内可放多个场景

### 2. 确认接口契约

从接口文档或抓包确认：

- method、path（配合 `{{env.api.prefix}}`）
- 鉴权方式：Bearer / Cookie / 无
- 请求参数：query / json / form / 文件
- 成功响应字段
- 失败场景：401 / 400 / 404 / 405 等

### 3. 写 YAML

需要登录的接口（推荐模板）：

```yaml
# testcases/ecommerce/api/product/product_list.yaml
- config:
    name: "电商-商品-商品列表"
    priority: "P0"
    tags: ["smoke", "product", "api", "p0", "ecommerce"]

- setup:
    # 复用公共登录片段，提取 bearerToken
    - include: "auth_login.yaml"

- test:
    name: "场景1 获取商品列表（正向，P0）"
    request:
      method: GET
      url: "{{env.api.base_url}}{{env.api.prefix}}/products/"
      headers:
        Authorization: "Bearer {{bearerToken}}"
      params:
        page: 1
        page_size: 10
    extract:
      first_product_id: "$.results[0].id"
    validate:
      - eq: ["status_code", 200]
      - not_null: ["$.results"]
      - type: ["$.results", "list"]
      - schema: "product/product_list.json"   # 可选
      - max_time: [800]

- test:
    name: "场景2 未携带 Token 应返回 401"
    request:
      method: GET
      url: "{{env.api.base_url}}{{env.api.prefix}}/products/"
    validate:
      - eq: ["status_code", 401]

- test:
    name: "场景3 不存在的商品应返回 404"
    request:
      method: GET
      url: "{{env.api.base_url}}{{env.api.prefix}}/products/999999/"
      headers:
        Authorization: "Bearer {{bearerToken}}"
    validate:
      - eq: ["status_code", 404]
```

公开接口（不需要登录）：

```yaml
- config:
    name: "电商-商品-商品详情（公开）"
    priority: "P0"
    tags: ["smoke", "product", "api", "p0", "ecommerce"]

- test:
    name: "场景1 获取商品详情"
    request:
      method: GET
      url: "{{env.api.base_url}}{{env.api.prefix}}/products/1/"
    validate:
      - eq: ["status_code", 200]
      - not_null: ["$.id"]
```

约定：

| 项 | 要求 |
|---|---|
| 根节点 | 必须是 list |
| 每个元素 | 只能是 `config` / `setup` / `test` / `teardown` |
| `test` | 至少一个 |
| 地址 | `{{env.api.base_url}}{{env.api.prefix}}`，不要写死 host |
| 登录 | `include: "auth_login.yaml"` 后使用 `{{bearerToken}}` |
| tags | 至少包含 `api`、模块名；建议加业务域、`p0/p1`、`smoke` |
| 场景顺序 | P0 正向放最前，一个 YAML 内失败即停 |

### 4.（可选）新增响应 Schema

路径：`data/schemas/<业务域>/<接口名>.json`

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "type": "object",
  "required": ["count", "results"],
  "properties": {
    "count": { "type": "integer" },
    "results": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["id"],
        "properties": { "id": { "type": "integer" } }
      }
    }
  },
  "additionalProperties": true
}
```

YAML 中写 `schema: "product/product_list.json"`。

### 5. 自检与运行

```bash
# 静态预检（语法、结构、变量）
python scripts/dry_run.py --module=ecommerce

# 只收集，确认用例被识别
pytest --collect-only -q testcases/ecommerce/api/product/product_list.yaml

# 只跑这个接口
python run.py api --env=test --case=product_list -q

# 跑完生成本地 Allure HTML
python run.py api --env=test --case=product_list   # 默认生成 reports/allure-report
```

Jenkins：

1. `API_TEST` → **Build with Parameters**
2. `ENV=test`
3. `CASE_TYPE=api`
4. `CASE=product_list`（留空跑全部）
5. Build

---

## 三、新增场景用例

### 1. 什么时候用

满足以下之一时用场景用例：

- 需要串多个接口验证业务闭环
- 上一步的返回值是下一步的输入（token、订单号、资源 id）
- 单接口都通过但链路不通（典型：鉴权、刷新、状态流转）

### 2. 路径

```text
testcases/ecommerce/scenario/auth_flow_e2e.yaml
                      └scenario（固定）  └链路名
```

`scenario/` 下**暂时平铺**，不再分业务域；链路多了再考虑分层。

### 3. 模板（登录 → 查询 → 刷新 → 再查询）

```yaml
# testcases/ecommerce/scenario/auth_flow_e2e.yaml
- config:
    name: "电商-认证-登录/查询/刷新 全链路"
    priority: "P0"
    tags: ["smoke", "auth", "e2e", "scenario", "p0", "ecommerce"]

- test:
    name: "① 登录获取 Token"
    request:
      method: POST
      url: "{{env.api.base_url}}{{env.api.prefix}}/auth/token/"
      json:
        username: "{{env.accounts.admin.username}}"
        password: "{{env.accounts.admin.password}}"
    extract:
      bearerToken: "$.access"
      refresh_token: "$.refresh"
    validate:
      - eq: ["status_code", 200]
      - not_null: ["$.access"]
      - not_null: ["$.refresh"]

- test:
    name: "② 用 access 查询当前用户"
    request:
      method: GET
      url: "{{env.api.base_url}}{{env.api.prefix}}/auth/me/"
      headers:
        Authorization: "Bearer {{bearerToken}}"
    validate:
      - eq: ["status_code", 200]
      - eq: ["$.username", "{{env.accounts.admin.username}}"]

- test:
    name: "③ 用 refresh 换取新 access"
    request:
      method: POST
      url: "{{env.api.base_url}}{{env.api.prefix}}/auth/token/refresh/"
      json:
        refresh: "{{refresh_token}}"
    extract:
      refreshedBearerToken: "$.access"
    validate:
      - eq: ["status_code", 200]
      - not_null: ["$.access"]

- test:
    name: "④ 用新 access 再次查询当前用户"
    request:
      method: GET
      url: "{{env.api.base_url}}{{env.api.prefix}}/auth/me/"
      headers:
        Authorization: "Bearer {{refreshedBearerToken}}"
    validate:
      - eq: ["status_code", 200]
      - schema: "auth/user.json"
```

### 4. 场景用例的变量传递

- 上一步 `extract` 的变量会写入**当前用例的 case 上下文**，后续步骤可直接用 `{{变量名}}`
- `extract` 只从响应中取；造数请用 `variables:`
- 常用变量：`bearerToken`、`refresh_token`、资源 id、订单号
- 一个场景一个 YAML，步骤之间不要依赖其他 YAML 的上下文

### 5. 运行

```bash
# 只跑这个链路
python run.py scenario --env=test --case=auth_flow_e2e -q

# 全部场景
python run.py scenario --env=test -q
```

Jenkins：`CASE_TYPE=scenario`，`CASE=auth_flow_e2e`。

---

## 四、通用规则

### 1. 一个 YAML = 一个 pytest 用例

- 文件内多个 `test:` 场景**不是独立用例**
- 默认失败即停：某个场景失败后，同文件后续场景不执行
- 失败后仍会尝试执行 `teardown`
- 场景顺序要按重要性排：P0 正向在前

### 2. 变量

| 写法 | 用途 |
|---|---|
| `{{env.api.base_url}}` | 环境配置 |
| `{{bearerToken}}` | setup/前一步 extract 的上下文变量 |
| `{{faker.unique_phone}}` | 造数 |
| `{{time.offset_days(30)}}` | 时间 |
| `{{random.int(1,100)}}` | 随机数 |

整串单占位符保留原始类型；多个占位符拼接为字符串。

### 3. 断言

| 断言 | 示例 |
|---|---|
| 状态码 | `- eq: ["status_code", 200]` |
| 字段 | `- eq: ["$.username", "admin"]` |
| 非空 | `- not_null: ["$.id"]` |
| 类型 | `- type: ["$.results", "list"]` |
| 包含 | `- contains: ["$.msg", "成功"]` |
| Schema | `- schema: "auth/user.json"` |
| 性能 | `- max_time: [800]` |

错误响应如果为空体，**只断言状态码**，不要断言 `$.detail`。

### 4. 鉴权

- 登录片段：`data/fragments/auth_login.yaml`
- 提取变量名：`bearerToken`、`refresh_token`
- 请求头：`Authorization: "Bearer {{bearerToken}}"`
- 不要写死账号密码，用 `{{env.accounts.*}}`

### 5. 造数与清理

#### 5.1 两套机制先分清

| 机制 | 适用 | 是否自动 |
|---|---|---|
| YAML `variables` + `teardown` | 所有 YAML 用例 | 否，必须显式写 teardown |
| `TrashBin` + `data_factory` | Python 编写的用例/脚本 | 是，fixture / session 结束时统一清理 |

> 重要：YAML 的 `extract` **不会自动登记**到 TrashBin；YAML 用例请用 `teardown` 显式清理。

#### 5.2 造数：用 `variables`

`variables` 不发送请求，只把解析后的值写入当前用例上下文，后续步骤可直接引用：

```yaml
- setup:
    - test:
        name: "[前置] 生成测试数据"
        variables:
          test_username: "{{faker.unique_user_name}}"
          test_password: "{{faker.password}}"
          test_phone: "{{faker.unique_phone}}"
          test_email: "{{faker.unique_email}}"
          test_days: "{{time.offset_days(30)}}"
          test_count: "{{random.int(1, 10)}}"
```

常用 Faker 方法：

| 方法 | 说明 |
|---|---|
| `{{faker.unique_user_name}}` | 唯一用户名 |
| `{{faker.unique_phone}}` | 唯一手机号 |
| `{{faker.unique_email}}` | 唯一邮箱 |
| `{{faker.unique_name}}` | 带前缀的唯一名称 |
| `{{faker.name}}` / `{{faker.phone}}` / `{{faker.email}}` | 普通随机值 |
| `{{faker.password}}` / `{{faker.uuid}}` | 密码 / UUID |
| `{{faker.random_int(1, 100)}}` | 随机整数 |
| `{{faker.regexify('^[a-z]{8}$')}}` | 按正则生成 |

注意：

- 造数用 `variables`，不要用「发一个请求再 extract」的方式
- 尽量用 `unique_*`，避免并发/重复执行时数据冲突
- 整串单占位符会保留原始类型（`"{{random.int(1,10)}}"` 是 int，不是字符串）
- `variables` 可以写在 `setup`，也可以写在某个 `test` 步骤开头

#### 5.3 清理：用 `teardown`

推荐的「创建 → 提取 ID → 清理」完整写法：

```yaml
- config:
    name: "电商-用户-创建用户"
    priority: "P0"
    tags: ["api", "user", "p0", "ecommerce"]

- setup:
    - include: "auth_login.yaml"

- test:
    name: "场景1 创建用户"
    request:
      method: POST
      url: "{{env.api.base_url}}{{env.api.prefix}}/users/"
      headers:
        Authorization: "Bearer {{bearerToken}}"
      json:
        username: "{{faker.unique_user_name}}"
        phone: "{{faker.unique_phone}}"
        password: "{{faker.password}}"
    extract:
      test_user_id: "$.id"
    validate:
      - eq: ["status_code", 201]
      - not_null: ["$.id"]

- teardown:
    - test:
        name: "[清理] 删除测试用户"
        request:
          method: DELETE
          url: "{{env.api.base_url}}{{env.api.prefix}}/users/{{test_user_id}}/"
          headers:
            Authorization: "Bearer {{bearerToken}}"
```

执行顺序与容错：

1. `setup` → `test` 步骤 → `teardown`
2. `test` 失败时，`YamlRunner` 仍会尝试执行 `teardown`（异常被记录，不覆盖原始失败）
3. `teardown` 里的变量来自当前用例上下文，所以 **创建后要立刻 `extract` 出 ID**
4. 如果创建步骤就失败、ID 未产生：变量用在整串占位符（如 json 字段）会触发变量未定义；嵌在 URL 中则解析器保留原样发请求，通常得到 4xx。两种情况都不应依赖，建议清理用 setup 阶段生成的前缀或先确认资源存在
5. 多个资源要清理时，teardown 按「后创建先删除」的逆序写（与 TrashBin 的 LIFO 一致）

teardown 的断言建议：

- 删除接口成功返回 204/200：可以断言状态码
- 删除不存在返回 404：如果无法确定资源一定存在，**不要写严格断言**，或接受 204/404
- teardown 的目标是「尽量清干净」，不要因为清理断言把用例主结果改写成另一种失败

#### 5.4 高级：Python 用例用 TrashBin

只有 Python 用例/脚本能直接调用回收站：

```python
def test_create_user(data_factory):
    uid = create_user(...)                 # 自行造数
    data_factory.register("user", uid, {"phone": phone})
```

或直接：

```python
from core.cleanup import TrashBin, ResourceType

TrashBin.register(ResourceType.USER, user_id, {"phone": phone})
```

清理发生在：

- `data_factory` fixture 结束（每个用例）
- `pytest_sessionfinish`（整个会话，`TrashBin.cleanup_all(write_report=True)`）

但要注意当前配置：

| 项 | 当前行为 |
|---|---|
| `cleanup.enabled` | `test.yaml` 为 `false`（TrashBin 直接 no-op），`uat.yaml` 为 `true` |
| API 清理策略 | `CleanupStrategy.DEFAULT_API_MAP` 默认为空，需要按业务补充 |
| SQL 清理策略 | 仅预置 `order` / `payment`，依赖数据库开启 |
| 未知资源类型 | 跳过（skipped） |
| YAML | 不会自动注册，必须写 teardown |

所以：**普通 YAML 用例优先用 `variables` + `teardown`**；TrashBin 适合 Python 高级用例，且需要环境配置配合。

#### 5.5 一个接口有多个用例时，清理怎么执行

先明确「多个用例」是哪一种：

| 组织方式 | pytest 视角 | 清理次数 |
|---|---|---|
| 一个 YAML 内多个 `test:` 场景 | **一个 item** | `teardown` 只在文件末尾执行 **1 次** |
| 同一接口拆成多个 YAML 文件 | 多个 item | 每个文件各自执行自己的 `teardown` |
| 一个场景链路多个步骤 | 一个 item | 链路末尾执行 **1 次** |

##### 情况 A：一个 YAML 多个场景

```text
setup（1 次）
  ├─ 场景1 创建 A，extract user_id_a
  ├─ 场景2 创建 B，extract user_id_b
  └─ 场景3 ...
teardown（1 次，逆序删除 B、A）
```

注意：

1. 每个场景的资源 ID 要用**不同变量名**（`user_id_a` / `user_id_b`），否则后一个会覆盖前一个，teardown 只能删掉最后一个。
2. 某个场景失败后，同文件后续场景不执行，但 teardown 仍会尝试执行。
3. teardown 是按步骤顺序执行的；**某一步清理失败会中断后续清理步骤**（`_run_phase` 直接抛出），所以删除顺序和容错很重要。
4. 如果失败发生在「创建 B」之后、「extract user_id_b」之前，teardown 里的 `{{user_id_b}}` 未定义，该清理步骤失败并中断后面的 A 清理。清理逻辑越复杂，越建议拆文件。

多资源清理示例：

```yaml
- test:
    name: "场景1 创建用户 A"
    request: { method: POST, url: "{{env.api.base_url}}{{env.api.prefix}}/users/", json: { username: "{{faker.unique_user_name}}" } }
    extract: { user_id_a: "$.id" }

- test:
    name: "场景2 创建用户 B"
    request: { method: POST, url: "{{env.api.base_url}}{{env.api.prefix}}/users/", json: { username: "{{faker.unique_user_name}}" } }
    extract: { user_id_b: "$.id" }

- teardown:
    - test:
        name: "[清理] 删除用户 B"
        request: { method: DELETE, url: "{{env.api.base_url}}{{env.api.prefix}}/users/{{user_id_b}}/" }
    - test:
        name: "[清理] 删除用户 A"
        request: { method: DELETE, url: "{{env.api.base_url}}{{env.api.prefix}}/users/{{user_id_a}}/" }
```

##### 情况 B：同一接口拆多个 YAML

```text
testcases/ecommerce/api/user/user_create_ok.yaml
testcases/ecommerce/api/user/user_create_duplicate.yaml
```

- 每个文件是独立 item：独立 setup / test / teardown；
- 一个文件失败不影响另一个（除非 pytest `-x`）；
- 清理只针对本文件创建的数据，互不干扰；
- `--case=user_create` 会按文件名部分匹配同时命中两个文件。

适合：多个场景的清理逻辑差异大、需要失败隔离、单文件太长。

##### 情况 C：场景链路多个步骤

整个链路一个 teardown，按「后创建先删除」写：

```text
创建订单 → 创建支付 → teardown：删支付 → 删订单
```

链路中间失败时，未创建的资源 ID 未定义，清理步骤会失败并中断；建议每个资源单独 try 的 Python 用例，或把链路拆成多个 YAML。

##### teardown 失败时的行为与开关

- `test` 步骤失败：跳过同文件剩余场景，**尝试执行一次 teardown**；
- teardown 自身某步失败：由 `cleanup.continue_on_error` 决定后续行为；
- 配置项：`config/env/<env>.yaml` 的 `cleanup.continue_on_error`（默认 `true`）

```yaml
cleanup:
  continue_on_error: true   # true：单步失败后继续；false：遇错即停（旧行为）
```

行为差异：

| 配置 | 单步清理失败后 | 用例结果 |
|---|---|---|
| `true`（默认） | 记录日志 + Allure 附件，**继续执行剩余清理步骤** | 不因清理失败改变（主测试结果优先） |
| `false` | 立即中断该阶段剩余清理 | 清理异常向上抛，可能把用例标记失败 |

- 即使 `continue_on_error=true`，清理失败也会写入日志和 Allure（`Teardown Failures`），便于排查；
- 如果失败发生在 Phase 3 且开关为 `false`，`run_case` 的 `except` 会再尝试执行一次 teardown；
- 清理请求仍建议**幂等**（重复删除不报错，或接受 404）。

##### 并发执行

`--workers>1` 时每个 worker 是独立进程：

- YAML 分不到不同 worker，`context` / `TrashBin` 不共享；
- 每个 item 的 teardown 在自己的 worker 内执行；
- 不要依赖「A 文件创建的数据给 B 文件清理」。

#### 5.6 造数清理 Checklist

- [ ] 用 `faker.unique_*` 生成唯一数据，避免重复执行冲突
- [ ] 创建成功后立即 `extract` 资源 ID
- [ ] `teardown` 用同一 ID 删除，按逆序清理多个资源
- [ ] 删除断言宽松处理（204/200/404），避免清理失败影响主结果
- [ ] 不依赖 YAML 自动登记 TrashBin
- [ ] 生产环境只读，禁止造数/清理写操作

### 6. tags

- 单接口：`api`
- 场景：`scenario`、`e2e`
- 建议加：模块名、业务域、`p0/p1`、`smoke`
- tags 会注册成 pytest marker，可用 `-m "api and p0"`

### 7. 新模块 / 新业务域

```text
testcases/pim/api/product/product_detail.yaml
testcases/pim/scenario/product_publish_e2e.yaml
```

- 新模块无需注册，`--module=pim` 直接可用
- `api/` 下可自由增加业务域目录
- `scenario/` 保持平铺

---

## 五、用 OpenAPI/Swagger 生成骨架

有 OpenAPI 文件时可以先脚手架生成，再补断言：

```bash
python scripts/init_yaml.py \
  --swagger=openapi.json \
  --path=/api/v1/products/ \
  --method=get \
  --output=testcases/ecommerce/api/product/product_list.yaml
```

生成后重点检查：URL 前缀、鉴权、字段名、错误场景。

---

## 六、提交前 Checklist

- [ ] 文件在 `api/<业务域>/` 或 `scenario/` 下
- [ ] YAML 根节点是 list，元素只用 `config/setup/test/teardown`
- [ ] 至少一个 `test`，正向场景在第一个
- [ ] URL 使用 `{{env.api.base_url}}{{env.api.prefix}}`
- [ ] 需要登录时 include 了 `auth_login.yaml` 并带 `Authorization`
- [ ] tags 包含 `api` 或 `scenario`
- [ ] 错误场景按实际响应断言（空体只断状态码）
- [ ] `dry_run` 通过：`python scripts/dry_run.py --module=<module>`
- [ ] 本地单跑通过：`python run.py ... --case=<文件名>`
- [ ] Jenkins 用 `CASE_TYPE` + `CASE` 跑通

---

## 七、常见问题

| 现象 | 原因 / 处理 |
|---|---|
| 收集不到用例 | 文件不在 `testcases/` 下，或后缀不是 `.yaml/.yml` |
| `筛选后没有任何用例命中` | `--module` / `--case-type` / `--case` 拼写或类型不对 |
| `include 片段不存在` | 片段要放在 YAML 同目录或 `data/fragments/` |
| 变量未定义 | 检查上一步 `extract` 的 key 与引用名是否一致 |
| 401 | 没 include 登录片段，或 `Authorization` 头缺失/变量名错 |
| 断言字段不存在 | 先看 Allure 里附加的响应 Body，再调整 JSONPath |
| 一个场景失败后后面都没跑 | 一个 YAML 内失败即停，属预期；拆文件或调整顺序 |

## 八、相关文档

- [YAML 语法](yaml-syntax.md)
- [本地/CI 运行](running.md)
- [Jenkins 使用](jenkins.md)
- [CI 集成](ci-integration.md)
- [退出码](exit-codes.md)
