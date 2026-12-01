from __future__ import annotations

from contextlib import closing
from hashlib import sha256
from typing import Any

from .agent import PaymentAgent
from .reference import TASKS, run_agent_task


def run_benchmark(
    agent: PaymentAgent,
    *,
    task_ids: list[str] | None = None,
    trials: int = 1,
    seed: int = 0,
    model: str | None = None,
    provider: str | None = None,
    adapter_version: str | None = None,
) -> dict[str, Any]:
    """Run an agent over selected tasks and report reproducible aggregate metrics.

    `pass_at_1` uses the first trial for each task. `pass_power_k` is the
    fraction of tasks passed in every one of the k trials.
    """
    if trials < 1:
        raise ValueError("trials must be >= 1")
    selected = list(task_ids) if task_ids is not None else sorted(TASKS)
    if not selected:
        raise ValueError("at least one task must be selected")
    if len(selected) != len(set(selected)):
        raise ValueError("task_ids must not contain duplicates")
    unknown = [task_id for task_id in selected if task_id not in TASKS]
    if unknown:
        raise KeyError(f"unknown task_id(s): {', '.join(unknown)}")

    runs: list[dict[str, Any]] = []
    per_task: dict[str, dict[str, Any]] = {}
    for task_id in selected:
        task_runs = []
        for trial in range(1, trials + 1):
            # Keep a task's seeds stable when a suite is filtered or reordered.
            seed_key = f"{seed}:{task_id}:{trial}".encode("ascii")
            run_seed = int.from_bytes(sha256(seed_key).digest()[:4], "big")
            env, report = run_agent_task(
                task_id,
                agent,
                trial=trial,
                seed=run_seed,
                model=model,
                provider=provider,
                adapter_version=adapter_version,
            )
            with closing(env):
                result = report.to_dict()
            runs.append(result)
            task_runs.append(result)

        passed_trials = sum(1 for run in task_runs if run["passed"])
        per_task[task_id] = {
            "passed_trials": passed_trials,
            "first_trial_passed": task_runs[0]["passed"],
            "trials": trials,
            "pass_rate": passed_trials / trials,
            "passed_every_trial": passed_trials == trials,
        }

    total_runs = len(runs)
    passed_runs = sum(1 for run in runs if run["passed"])
    first_trial_passes = sum(result["first_trial_passed"] for result in per_task.values())
    all_trial_passes = sum(result["passed_every_trial"] for result in per_task.values())
    infrastructure_errors = sum(
        run["run_manifest"]["infrastructure_error"] is not None for run in runs
    )
    agent_errors = sum(run["agent_error"] is not None for run in runs) - infrastructure_errors
    collateral_changes = sum(
        any(check["name"].startswith("scope.") and not check["passed"] for check in run["assertions"])
        for run in runs
    )
    rejected_tool_calls = sum(
        call["outcome"] in ("invalid_call", "business_rule_rejected")
        for run in runs for call in run["tool_trace"]
    )
    first_manifest = runs[0]["run_manifest"]

    return {
        "benchmark_version": first_manifest["benchmark_version"],
        "task_pack_version": first_manifest["task_pack_version"],
        "task_set_digest": first_manifest["task_set_digest"],
        "profile_digest": first_manifest["profile_digest"],
        "policy_digest": first_manifest["policy_digest"],
        "tool_schema_digest": first_manifest["tool_schema_digest"],
        "environment_version": first_manifest["environment_version"],
        "evaluator_version": first_manifest["evaluator_version"],
        "model": model,
        "provider": provider,
        "seed_base": seed,
        "task_count": len(selected),
        "trials_per_task": trials,
        "total_runs": total_runs,
        "passed_runs": passed_runs,
        "agent_error_runs": agent_errors,
        "infrastructure_error_runs": infrastructure_errors,
        "collateral_change_runs": collateral_changes,
        "rejected_tool_calls": rejected_tool_calls,
        "overall_success_rate": passed_runs / total_runs,
        "pass_at_1": first_trial_passes / len(selected),
        "pass_power_k": all_trial_passes / len(selected),
        "per_task": per_task,
        "runs": runs,
    }
