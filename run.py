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
    python run.py api                           # 本地默认跑完自动生成 reports/allure-report
    python run.py api --no-allure-report        # 关闭本地自动生成 HTML
    python run.py api --clean-reports           # 先清空 reports/allure-results 与 reports/junit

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
import shutil
import subprocess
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

    # 6. 默认写入 Allure 结果（用例执行入口），直接 `pytest tests` 不会产生报告数据
    if not any(arg.startswith("--alluredir") for arg in rest):
        rest.append("--alluredir=reports/allure-results")

    if ci and "-q" not in rest and "--quiet" not in rest:
        rest.append("-q")

    return rest


def _extract_extra_flags(argv):
    """提取本地报告相关参数（不传给 pytest），返回 (pytest 参数, allure 输出目录, 是否清理, 是否禁用自动报告)"""
    args = []
    allure_report = None
    clean = False
    no_allure_report = False
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--no-allure-report":
            no_allure_report = True
            index += 1
            continue
        if arg == "--clean-reports":
            clean = True
            index += 1
            continue
        if arg == "--allure-report" or arg.startswith("--allure-report="):
            if "=" in arg:
                allure_report = arg.split("=", 1)[1] or "reports/allure-report"
                index += 1
            elif index + 1 < len(argv) and not argv[index + 1].startswith("-"):
                allure_report = argv[index + 1]
                index += 2
            else:
                allure_report = "reports/allure-report"
                index += 1
            continue
        args.append(arg)
        index += 1
    return args, allure_report, clean, no_allure_report


def _resolve_allure_report(argv, allure_report, no_allure_report):
    """
    计算本次是否生成 HTML：
        --allure-report[=DIR]  显式指定，优先
        --no-allure-report     关闭
        --ci                   交给 Jenkins，本地不自动生成
        其他本地运行           默认 reports/allure-report
    """
    if no_allure_report:
        return None
    if allure_report:
        return allure_report
    if "--ci" in argv:
        return None
    return "reports/allure-report"


def _clean_previous_reports():
    """清理上一次的 Allure 结果与 JUnit 文件，避免报告混入历史数据"""
    for path in ("reports/allure-results", "reports/junit"):
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
            print(f"[clean] 已删除 {path}")


def _generate_allure_report(results_dir, out_dir):
    """调用本机 allure CLI 生成 HTML 报告（未安装时仅提示，不影响用例退出码）"""
    allure = shutil.which("allure")
    if not allure:
        home = os.getenv("ALLURE_HOME")
        if home:
            candidate = os.path.join(home, "bin", "allure")
            if os.path.exists(candidate):
                allure = candidate
    if not allure:
        print("[warn] 未找到 allure 命令，跳过 HTML 生成（可设置 ALLURE_HOME 或安装后重试）")
        return
    if not os.path.isdir(results_dir):
        print(f"[warn] Allure 结果目录不存在: {results_dir}")
        return
    print(f"[allure] 生成报告: {results_dir} -> {out_dir}")
    # 部分受限环境（沙箱/CI）下 Java 默认临时目录不可写，指定到项目内临时目录
    tmp_dir = os.path.abspath(os.path.join("reports", ".allure-tmp"))
    os.makedirs(tmp_dir, exist_ok=True)
    child_env = dict(os.environ)
    child_env["TEMP"] = tmp_dir
    child_env["TMP"] = tmp_dir
    subprocess.run(
        [allure, "generate", results_dir, "-c", "-o", out_dir],
        check=False,
        env=child_env,
    )


if __name__ == "__main__":
    argv, allure_report, clean, no_allure_report = _extract_extra_flags(sys.argv[1:])
    pytest_args = build_args(argv)
    if clean:
        _clean_previous_reports()
    exit_code = pytest.main(pytest_args)
    report_dir_to_generate = _resolve_allure_report(
        argv, allure_report, no_allure_report
    )
    if report_dir_to_generate:
        results_dir = next(
            (arg.split("=", 1)[1] for arg in pytest_args if arg.startswith("--alluredir=")),
            "reports/allure-results",
        )
        _generate_allure_report(results_dir, report_dir_to_generate)
    sys.exit(exit_code)
