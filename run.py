# -*- coding: utf-8 -*-
"""
run.py —— 统一执行入口（内部就是 pytest.main，所有 pytest 参数都可用）

本地（快速反馈，控制台输出）：
    python run.py                               # 全部用例
    python run.py api                           # 只跑单接口用例
    python run.py scenario                      # 只跑场景用例
    python run.py -m api                        # 用 pytest marker 选（可布尔组合）
    python run.py api --case=token_obtain       # 只跑指定接口
    python run.py api --env=uat -x -v           # 调试：遇错即停、详细输出

CI（产出报告，供 Jenkins 归档 / 质量门禁消费）：
    python run.py --ci --case-type=api
    python run.py --ci --report-dir=reports/allure-results-mr \
                     --junit-dir=reports/junit/mr

CI 兼容参数（Jenkinsfile 里沿用的写法，这里统一翻译为 pytest 原生参数）：
    --tag=a,b             → -m "a or b"（a/b 为 YAML config.tags）
    --case-files=a,b      → 作为 pytest 目标文件
    --report-dir=DIR      → --alluredir=DIR
    --junit-dir=DIR       → --junitxml=DIR/junit.xml
    --timeout-per-case=N  → --timeout=N（pytest-timeout）
    --timeout-total=N     → 由 testcases/conftest.py 执行总时长看护
"""
import os
import sys

import pytest

# 位置参数简写 → pytest 参数（不区分大小写）
_SHORTCUTS = {
    "api": "--case-type=api",
    "single": "--case-type=api",
    "scenario": "--case-type=scenario",
}


def _take_value(args, index):
    """取出 --key=value 或 --key value 形式的值"""
    arg = args[index]
    if "=" in arg:
        return arg.split("=", 1)[1], index + 1
    if index + 1 < len(args):
        return args[index + 1], index + 2
    raise SystemExit(f"参数缺少取值: {arg}")


def _merge_mark_expression(args, expression):
    """把 --tag 翻译得到的表达式合并进已有的 -m（若有）"""
    if "-m" not in args:
        args.extend(["-m", expression])
        return

    pos = args.index("-m")
    if pos + 1 >= len(args):
        raise SystemExit("参数缺少取值: -m")
    args[pos + 1] = f"({args[pos + 1]}) and ({expression})"


def _ensure_parent(path):
    parent = os.path.dirname(os.path.abspath(path))
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)


def build_args(argv):
    """
    把简写与 CI 兼容参数翻译成 pytest 原生参数。

    - 显式传了 --case-type 时以显式参数为准
    - 简写只翻译「第一个参数」或「跟在 --key=value 之后的参数」，
      避免把 `-m api`、`-k api` 里的取值误当成简写
    - `--ci` 会补齐 Allure + JUnit 报告参数（可被 --report-dir / --junit-dir 覆盖）
    """
    args = list(argv)
    explicit_case_type = any(a.startswith("--case-type") for a in args)

    ci = False
    tags = []
    case_files = []
    report_dir = None
    junit_dir = None
    timeout_per_case = None
    rest = []

    index = 0
    while index < len(args):
        arg = args[index]

        if arg == "--ci":
            ci = True
            index += 1
            continue
        if arg == "--tag" or arg.startswith("--tag="):
            value, index = _take_value(args, index)
            tags.extend(t.strip() for t in value.split(",") if t.strip())
            continue
        if arg == "--case-files" or arg.startswith("--case-files="):
            value, index = _take_value(args, index)
            case_files.extend(t.strip() for t in value.split(",") if t.strip())
            continue
        if arg == "--report-dir" or arg.startswith("--report-dir="):
            report_dir, index = _take_value(args, index)
            continue
        if arg == "--junit-dir" or arg.startswith("--junit-dir="):
            junit_dir, index = _take_value(args, index)
            continue
        if arg == "--timeout-per-case" or arg.startswith("--timeout-per-case="):
            timeout_per_case, index = _take_value(args, index)
            continue

        rest.append(arg)
        index += 1

    # 1. 位置参数简写 → --case-type
    if not explicit_case_type:
        for pos, arg in enumerate(rest):
            if arg.startswith("-") or arg.lower() not in _SHORTCUTS:
                continue
            is_first = pos == 0
            prev_is_kv = pos > 0 and rest[pos - 1].startswith("-") and "=" in rest[pos - 1]
            if is_first or prev_is_kv:
                rest[pos] = _SHORTCUTS[arg.lower()]
                break

    # 2. --tag → -m
    if tags:
        _merge_mark_expression(rest, " or ".join(tags))

    # 3. --timeout-per-case → pytest-timeout
    if timeout_per_case:
        rest.append(f"--timeout={timeout_per_case}")

    # 4. --case-files → 目标文件
    rest.extend(case_files)

    # 5. 报告目录（CI 模式给默认值，显式参数优先）
    if report_dir:
        rest.append(f"--alluredir={report_dir}")
    elif ci:
        rest.append("--alluredir=reports/allure-results")

    if junit_dir:
        junit_xml = os.path.join(junit_dir, "junit.xml")
        _ensure_parent(junit_xml)
        rest.append(f"--junitxml={junit_xml}")
    elif ci:
        junit_xml = os.path.join("reports", "junit", "junit.xml")
        _ensure_parent(junit_xml)
        rest.append(f"--junitxml={junit_xml}")

    if ci and "-q" not in rest and "--quiet" not in rest:
        rest.append("-q")

    return rest


if __name__ == "__main__":
    sys.exit(pytest.main(build_args(sys.argv[1:])))
