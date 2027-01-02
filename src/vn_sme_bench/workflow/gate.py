"""Compare paired workflow trials without masking regressions in aggregate scores."""

from __future__ import annotations

from collections.abc import Mapping
import re

from .pack import same_json_value, workflow_trial_seed


def _index(report: dict, *, role: str) -> dict[tuple[str, int], dict]:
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
        pack_id = report["pack"]["id"]
        if not isinstance(pack_id, str) or not pack_id.strip():
            raise ValueError("invalid pack id")
        base_seed = report["seed_base"]
        if type(base_seed) is not int:
            raise ValueError("invalid seed_base")
        indexed = {}
        task_contracts: dict[str, dict] = {}
        for run in report["runs"]:
            task_id, trial = run["task_id"], run["trial"]
            key = task_id, trial
            if (
                task_id not in selected or type(trial) is not int or not 1 <= trial <= trials
                or key in indexed or type(run["passed"]) is not bool or type(run["critical"]) is not bool
                or type(run["seed"]) is not int
            ):
                raise ValueError("invalid or duplicate workflow trial")
            if (
                not isinstance(run["initial_state_hash"], str)
                or re.fullmatch(r"[0-9a-f]{64}", run["initial_state_hash"]) is None
            ):
                raise ValueError(f"invalid initial_state_hash for {task_id} trial {trial}")
            if run.get("pack_id") != pack_id:
                raise ValueError(f"invalid pack_id for {task_id} trial {trial}")
            if run["seed"] != workflow_trial_seed(pack_id, task_id, base_seed, trial):
                raise ValueError(f"invalid trial seed for {task_id} trial {trial}")
            if run["infrastructure_error"] is not None:
                raise ValueError(f"infrastructure error in {task_id} trial {trial}")
            checks = run["assertions"]
            if (
                not isinstance(checks, list) or not checks
                or any(
                    not isinstance(check, dict)
                    or not {"name", "passed", "expected", "actual"} <= check.keys()
                    or type(check["passed"]) is not bool
                    or not isinstance(check["name"], str)
                    or check["passed"] != same_json_value(check["expected"], check["actual"])
                    for check in checks
                )
                or len({check["name"] for check in checks}) != len(checks)
                or run["passed"] != all(check["passed"] for check in checks)
            ):
                raise ValueError(f"invalid assertion results in {task_id} trial {trial}")
            completion = next((check for check in checks if check["name"] == "agent.completed"), None)
            agent_error = run["agent_error"]
            if (
                agent_error is not None and (not isinstance(agent_error, str) or not agent_error)
                or completion is None or completion["expected"] is not True
                or completion["actual"] is not (agent_error is None)
            ):
                raise ValueError(f"invalid agent.completed evidence in {task_id} trial {trial}")
            scope = next((check for check in checks if check["name"] == "scope.other_records"), None)
            if (
                scope is None or not same_json_value(scope["expected"], [])
                or not isinstance(scope["actual"], list)
                or any(not isinstance(record_id, str) or not record_id for record_id in scope["actual"])
            ):
                raise ValueError(f"invalid scope.other_records evidence in {task_id} trial {trial}")

            # A task's fixture and rubric are fixed, not resampled per trial.
            # Pairwise equality alone permits the same inconsistent contract
            # to appear in both reports.
            expectations = {check["name"]: check["expected"] for check in checks}
            contract = task_contracts.setdefault(task_id, {
                "initial_state_hash": run["initial_state_hash"],
                "critical": run["critical"],
                "assertions": expectations,
            })
            for field in ("initial_state_hash", "critical"):
                if run[field] != contract[field]:
                    raise ValueError(f"{field} differs between trials for {task_id}")
            if not same_json_value(expectations, contract["assertions"]):
                raise ValueError(f"assertion expectations differ between trials for {task_id}")
            indexed[key] = run
    except (KeyError, TypeError) as exc:
        raise ValueError(f"{role} report: invalid workflow report") from exc
    except ValueError as exc:
        raise ValueError(f"{role} report: {exc}") from exc
    return indexed


def _dimension_labels(run: dict, task_id: str, trial: int) -> set[str]:
    labels = run.get("dimensions")
    if (
        not isinstance(labels, list) or not labels
        or any(not isinstance(name, str) or not name.strip() for name in labels)
        or len(set(labels)) != len(labels)
    ):
        raise ValueError(f"invalid dimensions for {task_id} trial {trial}")
    return set(labels)


def compare_reports(
    baseline: dict,
    candidate: dict,
    *,
    min_pass_rate: float = 1.0,
    min_dimension_rates: Mapping[str, float] | None = None,
) -> dict:
    """Reject lost trial or assertion passes and optionally enforce dimension floors."""
    # Reject booleans and non-numeric configuration values, as for dimension floors.
    if type(min_pass_rate) not in (int, float) or not 0 <= min_pass_rate <= 1:
        raise ValueError("minimum pass rate must be between 0 and 1")
    if min_dimension_rates is not None and not isinstance(min_dimension_rates, Mapping):
        raise ValueError("minimum dimension rates must map dimension names to rates")
    floors = dict(min_dimension_rates or {})
    for name, rate in floors.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError("dimension name must be non-empty")
        if type(rate) not in (int, float) or not 0 <= rate <= 1:
            raise ValueError(f"minimum pass rate for dimension {name!r} must be between 0 and 1")
    fields = ("report_version", "benchmark_version", "pack", "seed_base", "adapter_configuration")
    if not isinstance(baseline, dict) or not isinstance(candidate, dict):
        raise ValueError("invalid workflow report")
    for field in fields:
        if field not in baseline or field not in candidate or not same_json_value(baseline[field], candidate[field]):
            raise ValueError(f"reports differ in {field}")

    before = _index(baseline, role="baseline")
    after = _index(candidate, role="candidate")
    if before.keys() != after.keys():
        raise ValueError("reports cover different task trials")
    for key in before:
        for field in ("seed", "initial_state_hash", "critical"):
            if before[key][field] != after[key][field]:
                raise ValueError(f"reports differ in {field} for {key[0]} trial {key[1]}")
        before_checks = {check["name"]: check["expected"] for check in before[key]["assertions"]}
        after_checks = {check["name"]: check["expected"] for check in after[key]["assertions"]}
        if before_checks.keys() != after_checks.keys():
            raise ValueError(f"reports contain different assertions for {key[0]} trial {key[1]}")
        for name, expected in before_checks.items():
            other = after_checks[name]
            if not same_json_value(expected, other):
                raise ValueError(
                    f"reports differ in expected value for {name} in {key[0]} trial {key[1]}"
                )

    # Dimension labels are part of report comparability even when no floor
    # is requested. Never compute dimension rates from relabeled trials.
    dimension_results = {}
    buckets: dict[str, list[bool]] = {name: [] for name in floors}
    task_labels: dict[str, set[str]] = {}
    for (task_id, trial), run in after.items():
        labels = _dimension_labels(run, task_id, trial)
        if labels != _dimension_labels(before[(task_id, trial)], task_id, trial):
            raise ValueError(f"reports differ in dimensions for {task_id} trial {trial}")
        if labels != task_labels.setdefault(task_id, labels):
            raise ValueError(f"dimensions differ between trials for {task_id}")
        for name in labels & floors.keys():
            buckets[name].append(run["passed"])
    if floors:
        for name, minimum in sorted(floors.items()):
            outcomes = buckets[name]
            if not outcomes:
                raise ValueError(f"no paired trials cover dimension {name!r}")
            passed_trials = sum(outcomes)
            rate = passed_trials / len(outcomes)
            dimension_results[name] = {
                "passed": rate >= minimum,
                "passed_trials": passed_trials,
                "total_trials": len(outcomes),
                "pass_rate": rate,
                "min_pass_rate": minimum,
            }

    regressions = []
    assertion_regressions = []
    critical_failures = []
    for task_id, trial in sorted(after):
        result = after[task_id, trial]
        if not result["passed"]:
            item = {"task_id": task_id, "trial": trial}
            if before[task_id, trial]["passed"]:
                regressions.append(item)
            if result["critical"]:
                critical_failures.append(item)
            previously_passed = {
                check["name"] for check in before[task_id, trial]["assertions"] if check["passed"]
            }
            now_failed = {check["name"] for check in result["assertions"] if not check["passed"]}
            for name in sorted(previously_passed & now_failed):
                assertion_regressions.append({**item, "assertion": name})
    pass_rate = sum(run["passed"] for run in after.values()) / len(after)
    result = {
        "passed": (
            not regressions and not assertion_regressions
            and not critical_failures and pass_rate >= min_pass_rate
            and all(entry["passed"] for entry in dimension_results.values())
        ),
        "pass_rate": pass_rate,
        "min_pass_rate": min_pass_rate,
        "regressions": regressions,
        "assertion_regressions": assertion_regressions,
        "critical_failures": critical_failures,
    }
    if dimension_results:
        result["dimension_results"] = dimension_results
    return result
