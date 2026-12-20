"""Summarize Inspect logs by benchmark domain and apply explicit release thresholds."""
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

from inspect_ai.log import list_eval_logs, read_eval_log

THRESHOLDS = {
    "reasoning_benchmark": 0.80,
    "research_grounding_benchmark": 0.80,
    "mathematical_reasoning_benchmark": 0.80,
    "tool_use_benchmark": 0.80,
}


def main() -> None:
    log_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "evidence/benchmarks")
    rows = defaultdict(lambda: {"correct": 0, "total": 0, "status": "missing"})
    for info in list_eval_logs(str(log_dir)):
        log = read_eval_log(info)
        name = str(getattr(log.eval, "task", "unknown"))
        row = rows[name]
        row["status"] = str(log.status)
        samples = log.samples or []
        for sample in samples:
            row["total"] += 1
            scores = list((sample.scores or {}).values())
            if scores and any(
                score.value == "C" or score.value is True or score.value == 1
                for score in scores
            ):
                row["correct"] += 1

    domains = {}
    for task_name, threshold in THRESHOLDS.items():
        candidates = [(name, row) for name, row in rows.items() if task_name in name]
        if not candidates:
            domains[task_name] = {
                "status": "missing",
                "correct": 0,
                "total": 0,
                "accuracy": 0.0,
                "threshold": threshold,
                "qualified": False,
            }
            continue
        row = candidates[0][1]
        accuracy = row["correct"] / row["total"] if row["total"] else 0.0
        domains[task_name] = {
            **row,
            "accuracy": round(accuracy, 4),
            "threshold": threshold,
            "qualified": row["status"] == "success" and accuracy >= threshold,
        }

    result = {
        "benchmark_suite": "MUSITU synthetic Inspect AI v1",
        "model": os.environ.get("MUSITU_BENCHMARK_MODEL", ""),
        "model_scope": "the configured evaluation model only",
        "frontier_claim": False,
        "domains": domains,
        "qualified_for_configured_thresholds": all(
            item["qualified"] for item in domains.values()
        ),
    }
    log_dir.mkdir(parents=True, exist_ok=True)
    report_path = log_dir / "benchmark-report.json"
    report_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
