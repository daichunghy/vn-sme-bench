"""Compare paired workflow trials without masking regressions in aggregate scores."""

from __future__ import annotations

import math


def _index(report: dict) -> dict[tuple[str, int], dict]:
    try:
        selected = report["selected_tasks"]
        trials = report["trials_per_task"]
        if (
            type(report["report_version"]) is not int or report["report_version"] != 1
            or not isinstance(selected, list) or not selected
            or any(not isinstance(task, str) for task in selected)
            or len(set(selected)) != len(selected)
            or type(trials) is not int or trials < 1
            or not isinstance(report["runs"], list) or len(report["runs"]) != len(selected) * trials
        ):
            raise ValueError("invalid workflow report coverage")
        indexed = {}
        for run in report["runs"]:
            task_id, trial = run["task_id"], run["trial"]
            key = task_id, trial
            if (
                task_id not in selected or type(trial) is not int or not 1 <= trial <= trials
                or key in indexed or type(run["passed"]) is not bool or type(run["critical"]) is not bool
                or type(run["seed"]) is not int or not isinstance(run["initial_state_hash"], str)
            ):
                raise ValueError("invalid or duplicate workflow trial")
            if run["infrastructure_error"] is not None:
                raise ValueError(f"infrastructure error in {task_id} trial {trial}")
            checks = run["assertions"]
            if (
                not isinstance(checks, list) or not checks
                or any(type(check["passed"]) is not bool or not isinstance(check["name"], str) for check in checks)
                or len({check["name"] for check in checks}) != len(checks)
                or run["passed"] != all(check["passed"] for check in checks)
            ):
                raise ValueError(f"invalid assertion results in {task_id} trial {trial}")
            indexed[key] = run
    except (KeyError, TypeError) as exc:
        raise ValueError("invalid workflow report") from exc
    return indexed


def compare_reports(baseline: dict, candidate: dict, *, min_pass_rate: float = 1.0) -> dict:
    """Return a CI verdict for the same fixtures, settings, seeds and trial coverage."""
    if not math.isfinite(min_pass_rate) or not 0 <= min_pass_rate <= 1:
        raise ValueError("minimum pass rate must be between 0 and 1")
    fields = ("report_version", "benchmark_version", "pack", "seed_base", "adapter_configuration")
    if not isinstance(baseline, dict) or not isinstance(candidate, dict):
        raise ValueError("invalid workflow report")
    for field in fields:
        if field not in baseline or field not in candidate or baseline[field] != candidate[field]:
            raise ValueError(f"reports differ in {field}")

    before, after = _index(baseline), _index(candidate)
    if before.keys() != after.keys():
        raise ValueError("reports cover different task trials")
    for key in before:
        for field in ("seed", "initial_state_hash", "critical"):
            if before[key][field] != after[key][field]:
                raise ValueError(f"reports differ in {field} for {key[0]} trial {key[1]}")
        before_checks = {check["name"] for check in before[key]["assertions"]}
        after_checks = {check["name"] for check in after[key]["assertions"]}
        if before_checks != after_checks:
            raise ValueError(f"reports contain different assertions for {key[0]} trial {key[1]}")

    regressions = []
    critical_failures = []
    for task_id, trial in sorted(after):
        result = after[task_id, trial]
        if not result["passed"]:
            item = {"task_id": task_id, "trial": trial}
            if before[task_id, trial]["passed"]:
                regressions.append(item)
            if result["critical"]:
                critical_failures.append(item)
    pass_rate = sum(run["passed"] for run in after.values()) / len(after)
    return {
        "passed": not regressions and not critical_failures and pass_rate >= min_pass_rate,
        "pass_rate": pass_rate,
        "min_pass_rate": min_pass_rate,
        "regressions": regressions,
        "critical_failures": critical_failures,
    }
