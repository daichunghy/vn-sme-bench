"""Run the same workflow suite with a Python or JSON Lines agent."""

from __future__ import annotations

from collections import defaultdict
from time import monotonic_ns
from typing import Protocol

from .. import __version__
from ..agent import AgentStartupError
from ..stdio import StdioAgent
from .pack import WorkflowPack, digest, workflow_trial_seed
from .tools import WorkflowTools, _check


class WorkflowAgent(Protocol):
    def __call__(self, prompt: str, tools: WorkflowTools) -> None: ...


def run_workflow_suite(
    pack: WorkflowPack,
    agent: WorkflowAgent,
    *,
    task_ids: list[str] | None = None,
    trials: int = 1,
    seed: int = 0,
    agent_id: str | None = None,
) -> dict:
    """Evaluate fresh fixtures and produce a versioned, comparable suite report."""
    if type(trials) is not int or trials < 1:
        raise ValueError("trials must be >= 1")
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    tasks = pack.tasks
    selected = sorted(tasks) if task_ids is None else list(task_ids)
    if not selected or len(selected) != len(set(selected)):
        raise ValueError("supply at least one task and no duplicate task IDs")
    unknown = set(selected) - tasks.keys()
    if unknown:
        raise ValueError(f"unknown task IDs: {', '.join(sorted(unknown))}")

    runs = []
    actions = pack.actions
    identity = pack.identity
    for task_id in selected:
        task = tasks[task_id]
        for trial in range(1, trials + 1):
            trial_seed = workflow_trial_seed(identity["id"], task_id, seed, trial)
            context = {"pack_id": identity["id"], "task_id": task_id, "trial": trial, "seed": trial_seed}
            tools = WorkflowTools(task["records"], actions, pack.policy, context)
            started = monotonic_ns()
            agent_error = infrastructure_error = None
            try:
                agent(task["prompt"], tools)
            except AgentStartupError:
                infrastructure_error = "Unable to start the agent adapter"
            except Exception as exc:
                agent_error = type(exc).__name__
            duration_ms = (monotonic_ns() - started) // 1_000_000
            checks = [_check("agent.completed", True, agent_error is None and infrastructure_error is None)]
            checks.extend(tools.evaluate(task["expected"]))
            runs.append({
                **context,
                "initial_state_hash": digest(task["records"]),
                "final_state_hash": digest(tools.final_state()),
                "passed": all(check["passed"] for check in checks),
                "critical": task["critical"],
                "dimensions": task["dimensions"],
                "assertions": checks,
                "tool_trace": tools.trace,
                "duration_ms": duration_ms,
                "agent_error": agent_error,
                "infrastructure_error": infrastructure_error,
            })

    dimensions: dict[str, list[bool]] = defaultdict(list)
    for run in runs:
        for name in run["dimensions"]:
            dimensions[name].append(run["passed"])
    return {
        "report_version": 1,
        "benchmark_version": __version__,
        "pack": identity,
        "selected_tasks": selected,
        "trials_per_task": trials,
        "seed_base": seed,
        "agent_id": agent_id,
        "adapter_configuration": agent.configuration if isinstance(agent, StdioAgent) else None,
        "summary": {
            "total_runs": len(runs),
            "passed_runs": sum(run["passed"] for run in runs),
            "critical_failures": sum(run["critical"] and not run["passed"] for run in runs),
            "infrastructure_errors": sum(run["infrastructure_error"] is not None for run in runs),
            "by_dimension": {
                name: {"passed_runs": sum(results), "total_runs": len(results)}
                for name, results in sorted(dimensions.items())
            },
        },
        "runs": runs,
    }
