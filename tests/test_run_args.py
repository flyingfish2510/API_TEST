# -*- coding: utf-8 -*-
"""run.py 参数翻译的单元测试（离线）。"""
from run import _extract_extra_flags, build_args


def test_shortcut_translated_to_case_type():
    assert "--case-type=api" in build_args(["api"])
    assert "--case-type=scenario" in build_args(["scenario"])


def test_default_allure_dir_added():
    assert "--alluredir=reports/allure-results" in build_args(["api"])


def test_ci_adds_report_args():
    args = build_args(["--ci", "api"])
    assert "--alluredir=reports/allure-results" in args
    assert any(a.startswith("--junitxml=") for a in args)
    assert "-q" in args


def test_tag_merges_with_existing_marker_expression():
    args = build_args(["--tag=smoke", "-m", "api"])
    assert "-m" in args
    assert "smoke" in args[args.index("-m") + 1]
    assert "api" in args[args.index("-m") + 1]


def test_extra_flags_are_not_passed_to_pytest():
    args, allure_dir, clean = _extract_extra_flags(
        ["api", "--allure-report", "out-dir", "--clean-reports"]
    )
    assert args == ["api"]
    assert allure_dir == "out-dir"
    assert clean is True


def test_allure_report_default_dir():
    args, allure_dir, clean = _extract_extra_flags(["--allure-report"])
    assert args == []
    assert allure_dir == "reports/allure-report"
    assert clean is False
