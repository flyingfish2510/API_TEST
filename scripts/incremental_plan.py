# -*- coding: utf-8 -*-
"""
scripts/incremental_plan.py
---------------------------
根据 git diff 变更文件列表，计算本次需要执行的 YAML 用例（MR 增量执行用）。

用法：
    git diff --name-only origin/master...HEAD > changed_files.txt
    python scripts/incremental_plan.py \
        --changed-files=changed_files.txt \
        --output=reports/artifacts/incremental-plan.json

输出结构：
    {"mode": "incremental" | "smoke", "files": [...], "tag": "smoke", "reason": "..."}

说明：
    mode=smoke 时 files 为空，CI 应改用 --tag=smoke 执行。
"""
import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent.resolve()
sys.path.insert(0, str(PROJECT_ROOT))

from core.strategy.incremental_runner import IncrementalRunner  # noqa: E402


def main():
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    parser = argparse.ArgumentParser(description="计算增量执行计划")
    parser.add_argument("--changed-files", required=True, help="git diff 输出的变更文件列表")
    parser.add_argument(
        "--testcases-root",
        default=str(PROJECT_ROOT / "testcases"),
        help="用例根目录",
    )
    parser.add_argument("--output", required=True, help="计划输出 JSON 路径")
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args()

    plan = IncrementalRunner.calculate_plan(
        changed_files_path=args.changed_files,
        testcases_root=args.testcases_root,
        output_path=args.output,
    )

    print(json.dumps(plan, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
