# -*- coding: utf-8 -*-
"""
scripts/baseline_compare.py
---------------------------
对比本次质量报告与历史基线，计算「新增失败」用例（发版门禁用）。

用法：
    python scripts/baseline_compare.py \
        --current=reports/artifacts/release-report.json \
        --baseline-dir=reports/artifacts \
        --output=reports/artifacts/release-diff.json

基线选取：--baseline-dir 下除 --current 外、修改时间最新的 *report*.json
输出：
    {"current": "...", "baseline": "...", "new_failures": 2,
     "new_failure_cases": [...], "fixed_failures": 1, "fixed_cases": [...]}

退出码：0（对比完成即成功；是否存在新增失败由调用方判定）
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).parent.parent.resolve()


def _load_json(path: Path) -> Dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception as e:  # noqa: BLE001
        print(f"[WARN] 跳过无法解析的文件 {path}: {e}", file=sys.stderr)
        return {}


def _failed_names(report: Dict[str, Any]) -> List[str]:
    names = []
    for case in report.get("failed_cases", []) or []:
        if isinstance(case, dict):
            name = case.get("full_name") or case.get("name")
            if name:
                names.append(str(name))
    return names


def _pick_baseline(baseline_dir: Path, current: Path) -> Path:
    candidates = [
        path
        for path in baseline_dir.glob("*report*.json")
        if path.resolve() != current.resolve() and path.is_file()
    ]
    if not candidates:
        return Path()
    return max(candidates, key=lambda p: p.stat().st_mtime)


def main():
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    parser = argparse.ArgumentParser(description="对比质量报告与基线，计算新增失败")
    parser.add_argument("--current", required=True, help="本次质量报告 JSON")
    parser.add_argument("--baseline-dir", required=True, help="基线报告所在目录")
    parser.add_argument("--output", required=True, help="对比结果输出路径")
    args = parser.parse_args()

    current_path = Path(args.current)
    if not current_path.exists():
        print(f"[ERROR] 当前报告不存在: {current_path}", file=sys.stderr)
        return 2

    try:
        current = json.loads(current_path.read_text(encoding="utf-8-sig"))
    except Exception as e:  # noqa: BLE001
        print(f"[ERROR] 当前报告无法解析: {current_path} - {e}", file=sys.stderr)
        return 2
    current_failed = _failed_names(current)

    baseline_path = _pick_baseline(Path(args.baseline_dir), current_path)
    baseline_failed: List[str] = []
    if baseline_path and baseline_path.exists():
        baseline_failed = _failed_names(_load_json(baseline_path))

    new_cases = [name for name in current_failed if name not in baseline_failed]
    fixed_cases = [name for name in baseline_failed if name not in current_failed]

    diff = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "current": str(current_path),
        "baseline": str(baseline_path) if baseline_path else "",
        "current_failed": len(current_failed),
        "baseline_failed": len(baseline_failed),
        "new_failures": len(new_cases),
        "new_failure_cases": new_cases,
        "fixed_failures": len(fixed_cases),
        "fixed_cases": fixed_cases,
    }

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(diff, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        f"新增失败 {diff['new_failures']} 个，修复 {diff['fixed_failures']} 个"
        f"（基线: {diff['baseline'] or '无'}）"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
