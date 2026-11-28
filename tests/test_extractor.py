# -*- coding: utf-8 -*-
"""响应提取器单元测试（用假响应对象，离线）。"""
from core.engine.extractor import Extractor


class FakeResponse:
    def __init__(self, body, headers=None, status_code=200):
        self._body = body
        self.headers = headers or {}
        self.status_code = status_code
        self.text = str(body)

    def json(self):
        return self._body


def test_jsonpath_extract():
    resp = FakeResponse({"data": {"id": 7, "name": "demo"}})
    result = Extractor.extract(resp, {"item_id": "$.data.id"})
    assert result["item_id"] == 7


def test_header_extract():
    resp = FakeResponse(
        {"ok": True},
        headers={"X-Trace-Id": "trace-123", "Set-Cookie": "sid=abc; Path=/"},
    )
    result = Extractor.extract(
        resp, {"trace_id": {"source": "header", "name": "X-Trace-Id"}}
    )
    assert result["trace_id"] == "trace-123"
