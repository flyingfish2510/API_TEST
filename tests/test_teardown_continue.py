# -*- coding: utf-8 -*-
"""teardown 逐条容错行为测试（不访问网络）。"""
import pytest

from core.engine.yaml_runner import YamlRunner


def _steps():
    return [
        {"name": "clean-1", "request": {"method": "DELETE", "url": "/a"}},
        {"name": "clean-2", "request": {"method": "DELETE", "url": "/b"}},
    ]


def _patch(monkeypatch, calls, fail=True):
    def fake_run_step(cls, step_data, api_client, phase_name):
        calls.append(step_data["name"])
        if fail:
            raise RuntimeError("boom")

    monkeypatch.setattr(YamlRunner, "_run_step", classmethod(fake_run_step))
    monkeypatch.setattr(YamlRunner, "_attach_error", classmethod(lambda cls, *a: None))
    monkeypatch.setattr("core.engine.yaml_runner.allure.attach", lambda *a, **k: None)


def test_teardown_continues_after_failure(monkeypatch):
    calls = []
    _patch(monkeypatch, calls)
    YamlRunner._run_phase(_steps(), None, "teardown", continue_on_error=True)
    assert calls == ["clean-1", "clean-2"]


def test_teardown_stops_when_switch_disabled(monkeypatch):
    calls = []
    _patch(monkeypatch, calls)
    with pytest.raises(RuntimeError):
        YamlRunner._run_phase(_steps(), None, "teardown", continue_on_error=False)
    assert calls == ["clean-1"]


def test_non_teardown_phase_still_raises(monkeypatch):
    calls = []
    _patch(monkeypatch, calls)
    with pytest.raises(RuntimeError):
        YamlRunner._run_phase(_steps(), None, "test", continue_on_error=True)
    assert calls == ["clean-1"]
