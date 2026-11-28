# -*- coding: utf-8 -*-
"""
scripts/quality_report.py
-------------------------
从 Allure 结果生成质量报告（quality-report.json），供 scripts/quality_gate.py 消费。

数据来源：
    <allure-dir>/*-result.json   由 allure-pytest 生成，包含
        status / start / stop / labels(severity, epic, tag, ...)

优先级映射（YamlRunner._setup_allure 写入的 severity）：
    blocker → P0、critical → P1、normal → P2、minor → P3

用法：
    python scripts/quality_report.py
    python scripts/quality_report.py --allure-dir=reports/allure-results-mr \
        --output=reports/artifacts/mr-report.json --env=test
"""
import argparse
import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).parent.parent.resolve()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-5s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("quality_report")

SEVERITY_TO_PRIORITY = {
    "blocker": "P0",
    "critical": "P1",
    "normal": "P2",
    "minor": "P3",
}

FAILED_STATUSES = {"failed", "broken"}


def _load_result_files(allure_dir: Path) -> List[Dict[str, Any]]:
    """读取 Allure 结果文件（重试产生的重复结果按 historyId 保留最后一条）"""
    if not allure_dir.is_dir():
        raise FileNotFoundError(f"Allure 结果目录不存在: {allure_dir}")

    records: Dict[str, Dict[str, Any]] = {}
    for path in sorted(allure_dir.glob("*-result.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"跳过无法解析的结果文件 {path.name}: {e}")
            continue

        labels = {
            str(label.get("name")): label.get("value")
            for label in data.get("labels", [])
            if isinstance(label, dict) and label.get("name")
        }
        severity = str(labels.get("severity") or "").lower()
        module = str(labels.get("epic") or labels.get("parentSuite") or "unknown").lower()
        status = str(data.get("status") or "unknown").lower()
        start = data.get("start") or 0
        stop = data.get("stop") or 0

        record = {
            "name": data.get("name") or "unknown",
            "full_name": data.get("fullName") or "",
            "status": status,
            "priority": SEVERITY_TO_PRIORITY.get(severity, "P2"),
            "module": module,
            "duration_ms": max(0, int(stop) - int(start)),
            "message": ((data.get("statusDetails") or {}).get("message") or "")[:500],
            "tags": [
                label.get("value")
                for label in data.get("labels", [])
                if isinstance(label, dict) and label.get("name") == "tag"
            ],
        }

        # 同一用例的重试会产生多条结果，保留 stop 最大的（最后一次）
        key = data.get("historyId") or record["full_name"] or record["name"]
        previous = records.get(key)
        if previous is None or stop >= (previous.get("_stop") or 0):
            record["_stop"] = stop
            records[key] = record

    for record in records.values():
        record.pop("_stop", None)
    return list(records.values())


def _rate(passed: int, total: int) -> float:
    return round(passed * 100.0 / total, 2) if total else 0.0


def build_report(records: List[Dict[str, Any]], env: str) -> Dict[str, Any]:
    """汇总为 quality-report.json 结构"""
    total = len(records)
    passed = sum(1 for r in records if r["status"] == "passed")
    failed = sum(1 for r in records if r["status"] in FAILED_STATUSES)
    skipped = sum(1 for r in records if r["status"] == "skipped")
    unknown = total - passed - failed - skipped

    # 通过率分母不含 skipped（跳过不算失败）
    effective = passed + failed + unknown

    def priority_stats(priority: str) -> Dict[str, Any]:
        group = [r for r in records if r["priority"] == priority]
        group_total = len(group)
        group_passed = sum(1 for r in group if r["status"] == "passed")
        group_failed = sum(1 for r in group if r["status"] in FAILED_STATUSES)
        # 通过率分母不含 skipped
        value = _rate(group_passed, group_passed + group_failed)
        return {
            "total": group_total,
            "failed": group_failed,
            "pass_rate": f"{value:.2f}%",
            "pass_rate_value": value,
        }

    p0 = priority_stats("P0")
    p1 = priority_stats("P1")

    by_module: Dict[str, Dict[str, Any]] = {}
    for record in records:
        module = record["module"] or "unknown"
        bucket = by_module.setdefault(
            module, {"total": 0, "passed": 0, "failed": 0, "skipped": 0}
        )
        bucket["total"] += 1
        if record["status"] == "passed":
            bucket["passed"] += 1
        elif record["status"] in FAILED_STATUSES:
            bucket["failed"] += 1
        elif record["status"] == "skipped":
            bucket["skipped"] += 1

    for module, bucket in by_module.items():
        bucket["pass_rate"] = f"{_rate(bucket['passed'], bucket['total']):.2f}%"
        bucket["pass_rate_value"] = _rate(bucket["passed"], bucket["total"])

    duration = round(sum(r["duration_ms"] for r in records) / 1000.0, 2)
    pass_rate_value = _rate(passed, effective)

    failed_cases = [
        {
            "name": r["name"],
            "full_name": r["full_name"],
            "priority": r["priority"],
            "module": r["module"],
            "status": r["status"],
            "message": r["message"],
        }
        for r in records
        if r["status"] in FAILED_STATUSES
    ]

    summary = {
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "pass_rate": f"{pass_rate_value:.2f}%",
        "pass_rate_value": pass_rate_value,
        "p0_pass_rate": f"{p0['pass_rate_value']:.2f}%",
        "p0_pass_rate_value": p0["pass_rate_value"],
        "p1_pass_rate": f"{p1['pass_rate_value']:.2f}%",
        "p1_pass_rate_value": p1["pass_rate_value"],
        "duration": duration,
    }

    # 顶层同时平铺关键字段，兼容 Jenkinsfile 里直接读取 report.failed 等写法
    return {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "env": env,
        **summary,
        "p0_total": p0["total"],
        "p0_failed": p0["failed"],
        "p1_total": p1["total"],
        "p1_failed": p1["failed"],
        "failed_cases": failed_cases,
        "by_module": by_module,
        "new_failures": [],
        "summary": summary,
    }


def main():
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    parser = argparse.ArgumentParser(description="从 Allure 结果生成质量报告")
    parser.add_argument(
        "--allure-dir",
        default=str(PROJECT_ROOT / "reports" / "allure-results"),
        help="Allure 结果目录",
    )
    parser.add_argument(
        "--output",
        default=str(PROJECT_ROOT / "reports" / "artifacts" / "quality-report.json"),
        help="输出 JSON 路径",
    )
    parser.add_argument(
        "--env",
        default=os.getenv("API_TEST_ENV", "test"),
        help="环境名（仅写入报告，便于追溯）",
    )
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args()

    if args.verbose:
        logger.setLevel(logging.DEBUG)

    try:
        records = _load_result_files(Path(args.allure_dir))
    except FileNotFoundError as e:
        logger.error(str(e))
        sys.exit(2)

    if not records:
        logger.error(f"未找到任何 Allure 结果: {args.allure_dir}")
        sys.exit(2)

    report = build_report(records, args.env)

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    logger.info(
        "质量报告已生成: %s | 总数 %s, 通过 %s, 失败 %s, 通过率 %s",
        output, report["total"], report["passed"], report["failed"], report["pass_rate"],
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
