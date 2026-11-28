# -*- coding: utf-8 -*-
"""变量解析器单元测试（离线，不访问网络）。"""
from common.context import context
from core.engine.variable_resolver import VariableResolver


def setup_function():
    context.push("unit-test")


def teardown_function():
    context.pop()


def test_env_namespace():
    value = VariableResolver.resolve("{{env.api.prefix}}")
    assert value == "/api/v1"


def test_context_value_keeps_type():
    context.set("unit_id", 42, scope="case")
    assert VariableResolver.resolve("{{unit_id}}") == 42


def test_mixed_placeholder_returns_string():
    assert VariableResolver.resolve("{{env.api.prefix}}/auth/me/") == "/api/v1/auth/me/"


def test_crypto_md5():
    value = VariableResolver.resolve("{{crypto.md5('abc')}}")
    assert isinstance(value, str) and len(value) == 32


def test_random_int_in_range():
    value = VariableResolver.resolve("{{random.int(1, 3)}}")
    assert isinstance(value, int) and 1 <= value <= 3
