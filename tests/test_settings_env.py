# -*- coding: utf-8 -*-
"""配置加载与环境变量覆盖的单元测试（不依赖网络）。"""
from config.settings import Settings


def test_env_override_with_double_underscore(monkeypatch):
    """API_TEST_<ENV>_<A>__<B> 应精确覆盖嵌套 key"""
    monkeypatch.setenv("API_TEST_TEST_API__BASE_URL", "http://dotted.example")
    settings = Settings(env="test")
    assert settings.get("api.base_url") == "http://dotted.example"


def test_env_override_with_single_underscore(monkeypatch):
    """兼容旧写法：单下划线按配置层级贪心匹配"""
    monkeypatch.setenv("API_TEST_TEST_DATABASE_DB_NAME", "legacy_db")
    settings = Settings(env="test")
    assert settings.get("database.db_name") == "legacy_db"


def test_env_override_accounts(monkeypatch):
    """账号覆盖与 YAML 用例使用的 accounts.<role>.<key> 路径一致"""
    monkeypatch.setenv("API_TEST_TEST_ACCOUNTS__ADMIN__USERNAME", "env_admin")
    monkeypatch.setenv("API_TEST_TEST_ACCOUNTS__ADMIN__PASSWORD", "env_pwd")
    settings = Settings(env="test")
    assert settings.get("accounts.admin.username") == "env_admin"
    assert settings.get("accounts.admin.password") == "env_pwd"


def test_default_values_without_override():
    """无环境变量时应读取 YAML 默认值"""
    settings = Settings(env="test")
    assert settings.get("api.prefix") == "/api/v1"
    assert settings.get("accounts.admin.username")
