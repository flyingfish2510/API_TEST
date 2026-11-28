# -*- coding: utf-8 -*-
"""断言与 schema 校验的单元测试（离线）。"""
import pytest

from common.exceptions import ApiAssertionError
from core.assertions.base_assert import BaseAssert
from core.assertions.smart_assert import SmartAssert
from core.assertions.schema_assert import SchemaAssert


def test_eq_and_not_eq():
    body = {"data": {"id": 7, "status": "PAID"}}
    BaseAssert.assert_eq(body, "$.data.id", 7)
    BaseAssert.assert_not_eq(body, "$.data.status", "FAILED")
    with pytest.raises(ApiAssertionError):
        BaseAssert.assert_eq(body, "$.data.id", 8)


def test_missing_field_fails():
    with pytest.raises(ApiAssertionError):
        BaseAssert.assert_eq({}, "$.data.id", 1)


def test_contains_and_not_null():
    body = {"msg": "登录成功", "token": "abc"}
    BaseAssert.assert_contains(body, "$.msg", "成功")
    SmartAssert.assert_not_null(body, "$.token")
    with pytest.raises(ApiAssertionError):
        SmartAssert.assert_not_null(body, "$.missing")


def test_schema_assert_accepts_valid_payload():
    payload = {
        "id": 1,
        "username": "admin",
        "date_joined": "2024-01-01T00:00:00Z",
    }
    SchemaAssert.assert_schema(payload, "auth/user.json")


def test_schema_assert_rejects_invalid_payload():
    payload = {"id": "not-an-int", "username": "admin"}
    with pytest.raises(Exception):
        SchemaAssert.assert_schema(payload, "auth/user.json")
