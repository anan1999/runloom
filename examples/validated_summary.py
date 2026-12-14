import math
from typing import Any, Dict, List


def _validate_numeric_time(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a numeric int or float, not bool or other type")
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be a finite positive number")
    return float(value)


def summarize(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not isinstance(rows, list):
        raise ValueError("rows must be a list")

    results = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Each row must be a dict")

        if (
            "runtime" not in row
            or "baseline_p95_ms" not in row
            or "candidate_p95_ms" not in row
            or "quality_passed" not in row
        ):
            raise ValueError("Row is missing required fields")

        quality_passed = row["quality_passed"]
        if not isinstance(quality_passed, bool):
            raise ValueError("quality_passed must be a bool")

        baseline = _validate_numeric_time(row["baseline_p95_ms"], "baseline_p95_ms")
        candidate = _validate_numeric_time(row["candidate_p95_ms"], "candidate_p95_ms")

        speedup = baseline / candidate
        accepted = quality_passed is True and candidate < baseline

        results.append(
            {
                "runtime": row["runtime"],
                "speedup": speedup,
                "accepted": accepted,
            }
        )

    return results
