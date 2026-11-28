# -*- coding: utf-8 -*-
"""
testcases/conftest.py
---------------------
Pytest 全局配置与 Fixture

职责：
    1. 注册自定义插件（使 Pytest 识别 .yaml）
    2. 提供全局 Fixture（api_client / auth_manager / data_factory）
    3. 管理 Session 生命周期（前置检查 / 后置清理）
    4. 配置命令行参数（--env / --module / --tag / --workers 等）

注意：
    本文件只负责 Pytest 层面的装配，
    具体执行逻辑由 core.engine.YamlRunner 负责。
"""
import os
import sys
import time
import logging
import pytest
import yaml
from pathlib import Path

# 项目根目录
PROJECT_ROOT = Path(__file__).parent.parent.resolve()
sys.path.insert(0, str(PROJECT_ROOT))

# 注册自定义插件（让 Pytest 识别 YAML）
pytest_plugins = [
    "core.plugins.pytest_plugins",
    "core.plugins.allure_plugins",
]

# 导入框架模块
from config import settings, get_current_env
from common.client import HttpClient, AuthManager
from common.context import context
from core.cleanup import TrashBin

logger = logging.getLogger(__name__)


# ============================================================
# Pytest 命令行参数
# ============================================================
def pytest_addoption(parser):
    """注册自定义命令行参数"""
    group = parser.getgroup("api-test", "API_TEST 框架参数")

    group.addoption(
        "--env",
        action="store",
        default=os.getenv("API_TEST_ENV", "test"),
        help="执行环境（local/test/uat/prod）",
    )
    group.addoption(
        "--module",
        action="store",
        default=None,
        help="只执行指定模块（如 ecommerce；all=全部）",
    )
    group.addoption(
        "--case-type",
        action="store",
        default="all",
        choices=["all", "api", "scenario", "single"],
        help="按用例类型筛选：api/single=单接口用例，scenario=场景用例，all=全部（默认）",
    )
    group.addoption(
        "--case",
        action="store",
        default=None,
        help="按接口/链路名筛选（YAML 文件名，支持逗号分隔多个、支持部分匹配），"
             "如 --case=token_obtain 或 --case=token_obtain,auth_me",
    )
    group.addoption(
        "--workers",
        action="store",
        default="1",
        help="并发进程数（对应 pytest-xdist 的 -n）",
    )
    group.addoption(
        "--retry",
        action="store",
        default="0",
        help="失败重试次数",
    )
    group.addoption(
        "--readonly",
        action="store_true",
        default=False,
        help="只读模式（生产巡检用）",
    )
    group.addoption(
        "--timeout-total",
        action="store",
        default="0",
        help="整个会话的总时长上限（秒），超时后停止后续用例（0=不限制）",
    )


def pytest_configure(config):
    """Pytest 启动时的配置初始化（在插件 configure 之前）"""
    # 0. 记录会话开始时间（供 --timeout-total 看护）
    config._api_test_start_time = time.time()

    # 1. 处理 --env 参数（切换环境）
    env = config.getoption("--env")
    if env:
        os.environ["API_TEST_ENV"] = env
        # 强制重新加载配置
        import importlib
        import config as config_module
        importlib.reload(config_module)
        # 更新全局 settings
        from config.settings import Settings
        new_settings = Settings()
        for k, v in new_settings.__dict__.items():
            if not k.startswith("_"):
                setattr(settings, k, v)

    # 2. 处理 --readonly 参数
    if config.getoption("--readonly"):
        os.environ["API_TEST_READONLY"] = "true"

    # 3. 处理 --workers（通过 pytest-xdist）
    workers = config.getoption("--workers")
    if workers and workers != "1":
        # 动态设置 xdist 的 numprocesses
        try:
            config.option.numprocesses = int(workers)
        except (ValueError, AttributeError):
            pass

    # 4. 处理 --retry（通过 pytest-rerunfailures）
    retry = config.getoption("--retry")
    if retry and retry != "0":
        try:
            config.option.reruns = int(retry)
        except (ValueError, AttributeError):
            pass

    # 5. 注册 YAML 的 config.tags 为 pytest marker，使 -m 可用
    _register_case_markers(config)

    # 6. 打印启动信息
    logger.info("=" * 60)
    logger.info(f"🚀 API_TEST 框架启动")
    logger.info(f"   环境:   {get_current_env()}")
    logger.info(f"   模块:   {config.getoption('--module') or 'all'}")
    logger.info(f"   类型:   {config.getoption('--case-type')}")
    logger.info(f"   接口:   {config.getoption('--case') or 'all'}")
    logger.info(f"   并发:   {workers}")
    logger.info(f"   重试:   {retry}")
    logger.info(f"   只读:   {config.getoption('--readonly')}")
    logger.info("=" * 60)


# ============================================================
# 标签 → pytest marker 映射
#   YAML 的 config.tags（api / scenario / p0 / smoke …）会被注册为同名 marker，
#   因此可以直接用 pytest 原生选择器：pytest -m api、-m "api and p0"、-m "not scenario"
# ============================================================
_TAGS_BY_PATH: dict = {}
_TAG_NAMES: set = set()


def _load_case_tags(path: Path) -> list:
    """读取单个 YAML 的 config.tags（只取第一个 config 节点，不解析 include）"""
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    if not isinstance(raw, list) or not raw or not isinstance(raw[0], dict):
        return []
    config = raw[0].get("config") or {}
    tags = config.get("tags") or []
    return [str(t).strip().lower() for t in tags if str(t).strip()]


def _register_case_markers(config) -> None:
    """扫描用例目录，注册所有出现过的 tag 为 marker（避免 --strict-markers 报错）"""
    root = PROJECT_ROOT / "testcases"
    if not root.exists():
        return
    for path in list(root.rglob("*.yaml")) + list(root.rglob("*.yml")):
        tags = _load_case_tags(path)
        _TAGS_BY_PATH[str(path.resolve()).lower()] = tags
        _TAG_NAMES.update(tags)

    for tag in sorted(_TAG_NAMES):
        config.addinivalue_line("markers", f"{tag}: 来自 YAML config.tags")


def pytest_itemcollected(item):
    """用例收集时把 YAML tags 挂成 marker（早于 -m 过滤，保证 -m 生效）"""
    path = getattr(item, "path", None)
    if path is None:
        return
    tags = _TAGS_BY_PATH.get(str(Path(str(path)).resolve()).lower(), [])
    for tag in tags:
        item.add_marker(tag)


def pytest_runtest_setup(item):
    """会话总时长看护：超过 --timeout-total 停止后续用例（退出码 1）"""
    try:
        limit = float(item.config.getoption("--timeout-total") or 0)
    except (ValueError, TypeError):
        limit = 0

    if limit <= 0:
        return

    start_time = getattr(item.config, "_api_test_start_time", None)
    if start_time and (time.time() - start_time) > limit:
        pytest.exit(
            f"[Timeout] 会话总时长已超过 {limit:g}s，停止后续用例",
            returncode=1,
        )


# ============================================================
# Session 级 Fixture（整个测试会话共享）
# ============================================================
@pytest.fixture(scope="session")
def env_name() -> str:
    """当前环境名"""
    return get_current_env()


@pytest.fixture(scope="session")
def api_client() -> HttpClient:
    """全局 HTTP 客户端（复用 Session，减少 TCP 握手）"""
    logger.info("[Fixture] 初始化 HttpClient")

    client = HttpClient(
        base_url=settings.get("api.base_url"),
        timeout=settings.get("api.timeout", 15),
        verify_ssl=settings.get("api.verify_ssl", False),
        retry_times=settings.get("api.retry_times", 2),
    )

    yield client

    # 清理
    client.close()
    logger.info("[Fixture] HttpClient 已关闭")


@pytest.fixture(scope="session")
def auth_manager(api_client) -> AuthManager:
    """全局认证管理器"""
    logger.info("[Fixture] 初始化 AuthManager")

    manager = AuthManager(api_client, env=get_current_env())

    yield manager

    # 清理缓存
    manager.clear_cache()
    logger.info("[Fixture] AuthManager 已清理")


@pytest.fixture(scope="session", autouse=True)
def health_check():
    """Session 启动前检查环境健康（失败立即中断）"""
    logger.info("[Session] 环境健康检查...")

    try:
        import requests
        base_url = settings.get("api.base_url")
        resp = requests.get(base_url, timeout=10, verify=False)
        if resp.status_code >= 500:
            pytest.exit(f"环境不健康: {base_url} 返回 {resp.status_code}", returncode=3)
        logger.info(f"[Session] 环境健康: {base_url} (HTTP {resp.status_code})")
    except Exception as e:
        logger.warning(f"[Session] 环境健康检查失败: {e}")

    yield


# ============================================================
# Function 级 Fixture（每个用例独立）
# ============================================================
@pytest.fixture
def context_sandbox():
    """用例级上下文（自动清理）"""
    # 用例开始
    context.push("fixture_case")

    yield context

    # 用例结束
    context.pop()


@pytest.fixture
def data_factory(api_client):
    """
    测试数据工厂（构造测试数据 + 自动回收）

    说明：
        框架的造数能力由 TrashBin（数据回收站）+ YAML 的 variables: 提供。
        此 fixture 以 TrashBin 为基础，提供统一的「登记造数 → 用例结束清理」入口，
        供 Python 编写的高级用例使用；YAML 用例无需依赖本 fixture。

    用法：
        def test_xxx(data_factory):
            uid = create_user()              # 自行造数
            data_factory.register("user", uid)  # 登记，用例结束后自动清理
    """
    class _DataFactory:
        def __init__(self, client):
            self.client = client

        def register(self, resource_type, resource_id, context=None):
            """登记造数资源，用例结束后由 TrashBin 统一回收"""
            TrashBin.register(resource_type, resource_id, context or {})

        def cleanup(self):
            """立即清理本工厂登记的资源（可选，Session 结束也会统一清理）"""
            TrashBin.cleanup_all(write_report=False)

    factory = _DataFactory(api_client)

    yield factory

    # 用例结束：触发一次清理（已清理过的资源不会重复处理）
    try:
        TrashBin.cleanup_all(write_report=False)
    except Exception as e:
        logger.warning(f"[Fixture] data_factory 清理异常: {e}")


@pytest.fixture
def trash_bin():
    """数据回收站（全局共享）"""
    return TrashBin


# ============================================================
# Session 结束清理
# ============================================================
def pytest_sessionfinish(session, exitstatus):
    """Session 结束时调用（在 pytest_plugins.py 的同名 hook 之前）"""
    logger.info("=" * 60)
    logger.info(f"🏁 Session 结束 | 退出码: {exitstatus}")

    # TrashBin 清理（如果还没被 pytest_plugins 清理）
    try:
        TrashBin.cleanup_all(write_report=True)
    except Exception as e:
        logger.warning(f"[Session] TrashBin 清理异常: {e}")

    logger.info("=" * 60)


# ============================================================
# 失败时的重试与分类
# ============================================================
def pytest_runtest_makereport(item, call):
    """用例结果报告（分类 Failed / Broken / Skipped）"""
    if call.when != "call":
        return

    # 由 core.plugins.pytest_plugins 统一处理
    pass


# ============================================================
# 用例筛选（模块 / 用例类型 / 指定接口）
# ============================================================
def _item_path(item) -> str:
    """统一取用例文件路径（兼容 pytest 新旧 API，统一为正斜杠）"""
    path = getattr(item, "path", None)
    if path is None:
        path = getattr(item, "fspath", "")
    return str(path).replace("\\", "/")


def _item_stem(item) -> str:
    """取用例文件名（不含扩展名），即接口/链路名"""
    return Path(_item_path(item)).stem.lower()


def _deselect(config, items, keep) -> None:
    """按条件保留用例，其余走 pytest 的 deselect 流程（报告可见「N deselected」）"""
    kept, dropped = [], []
    for item in items:
        (kept if keep(item) else dropped).append(item)

    if dropped:
        config.hook.pytest_deselected(items=dropped)
    items[:] = kept


def pytest_collection_modifyitems(config, items):
    """
    用例收集后的筛选，支持三种叠加使用的运行时选择：

        --module     按模块（testcases/<module>/）筛选，如 ecommerce
        --case-type  按类型筛选：api/single（单接口）、scenario（场景）、all（默认）
        --case       按接口/链路名筛选，支持逗号分隔与部分匹配，如 token_obtain,auth_me

    三者是「与」关系；筛选后为空时以退出码 2 中断，避免 CI 出现「0 用例但全绿」。
    """
    module = config.getoption("--module")
    case_type = (config.getoption("--case-type") or "all").lower()
    case_expr = config.getoption("--case")

    applied = []

    # 0. --module=all 等价于不按模块筛选（兼容 CI 中沿用已久的传参）
    if module and module.lower() == "all":
        logger.info("[Collection] --module=all 视为不按模块筛选")
        module = None

    # 1. 模块过滤
    if module:
        _deselect(config, items, lambda i: module in _item_path(i))
        applied.append(f"module={module}")

    # 2. 用例类型过滤（api/single 与 scenario 是模块下的第一层目录）
    if case_type != "all":
        kind = "api" if case_type in ("api", "single") else "scenario"
        _deselect(config, items, lambda i: f"/{kind}/" in _item_path(i))
        applied.append(f"case-type={kind}")

    # 3. 指定接口/链路过滤
    if case_expr:
        keywords = [k.strip().lower() for k in case_expr.split(",") if k.strip()]
        if keywords:
            _deselect(
                config, items,
                lambda i: any(k in _item_stem(i) for k in keywords),
            )
            applied.append(f"case={','.join(keywords)}")

    if applied:
        logger.info(
            f"[Collection] 筛选条件 {' '.join(applied)} → 命中 {len(items)} 个用例"
        )
        if not items:
            pytest.exit(
                f"[Collection] 筛选后没有任何用例命中（{' '.join(applied)}），"
                f"请检查 --module / --case-type / --case 是否拼写正确",
                returncode=2,
            )