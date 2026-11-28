# 多环境配置

框架通过 `config/env/<env>.yaml` 管理多环境，默认环境为 `test`。

## 一、环境文件

| 文件 | 用途 | 地址/凭据特点 |
|---|---|---|
| `config/env/local.yaml` | 本机调试 | 本机地址、允许写、DEBUG 日志 |
| `config/env/test.yaml` | 测试/CI 回归 | 默认环境，示例账号 |
| `config/env/uat.yaml` | 预发布验收 | HTTPS、SSL 校验、允许读写 |
| `config/env/prod.yaml` | 生产只读巡检 | `read_only: true`，写操作被 EnvGuard 拦截 |

选择环境（命令行优先于环境变量）：

```bash
pytest --env=uat
# 或
set API_TEST_ENV=uat && pytest
```

> 新增环境名需要同时加入 `Settings.SUPPORTED_ENVS`（`config/settings.py`）。

## 二、加载与覆盖顺序

从低到高：

1. `config/env/<env>.yaml` 的默认值
2. 环境变量 `API_TEST_<ENV>_<KEY>`
3. `__FROM_CREDENTIALS__` 占位符替换（按字段名读取环境变量）

## 三、环境变量命名

两种写法（大小写不敏感）：

| 写法 | 示例 | 覆盖结果 |
|---|---|---|
| 单下划线（贪心匹配） | `API_TEST_TEST_DATABASE_DB_NAME=legacy` | `database.db_name` |
| 双下划线（显式层级，推荐） | `API_TEST_TEST_API__BASE_URL=http://x` | `api.base_url` |
| 双下划线（嵌套） | `API_TEST_TEST_ACCOUNTS__ADMIN__USERNAME=foo` | `accounts.admin.username` |

也可以写进项目根目录的 `.env`（由 `python-dotenv` 自动加载，进程环境变量优先）。

## 四、凭据注入

`config/env/uat.yaml`、`prod.yaml` 中的敏感字段使用 `__FROM_CREDENTIALS__`：

```yaml
accounts:
  admin:
    username: "__FROM_CREDENTIALS__"
    password: "__FROM_CREDENTIALS__"
```

替换规则：读取 `API_TEST_<ENV>_<字段名大写>`，找不到时再尝试裸字段名（如 `USERNAME`）；仍未设置则保留占位符并打印 WARN。

> 注意：占位符只按**字段名**匹配，不区分路径。若多个位置都叫 `username`，需要分别设置或用第三节的显式覆盖写法。

```bash
# Jenkins Credentials / 本地环境变量示例
API_TEST_PROD_USERNAME=readonly_user
API_TEST_PROD_PASSWORD=******
```

## 五、安全约定

- 生产环境必须 `--readonly`；`EnvGuard` 会拦截所有写方法（`readonly_whitelist` 中登记过的只读 POST 除外）
- 测试环境的明文账号仅用于本地/CI 示例，共享环境请改为 `__FROM_CREDENTIALS__`
- `.env` 与真实凭据不要提交到仓库（`.gitignore` 已忽略 `.env`）

## 六、验证

```bash
# 查看当前环境解析结果（不会发请求）
.\.venv\Scripts\python.exe -c "import config; print(config.settings.get('api.base_url'))"

# 覆盖验证
API_TEST_TEST_API__BASE_URL=http://example.test python -c "import config; print(config.settings.get('api.base_url'))"
```
