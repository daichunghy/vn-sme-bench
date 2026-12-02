from __future__ import annotations

import argparse
import json
from contextlib import closing
from pathlib import Path

from .benchmark import run_benchmark
from .reference import TASKS, run_agent_task
from .reference_agent import run_reference_agent
from .stdio import PROTOCOL, StdioAgent
from .workflow import WorkflowPack, compare_reports, run_workflow_suite
from .workflow.pack import read_json


def _add_agent_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--agent-command", metavar="EXECUTABLE", help="Run an agent over JSON Lines")
    parser.add_argument("--agent-arg", action="append", default=[], help="Pass one argument to the executable")
    parser.add_argument("--timeout", type=float, help="Trial timeout in seconds for an external agent")
    parser.add_argument("--max-tool-calls", type=int, help="Tool-call budget per external trial")
    parser.add_argument("--model", help="Model identifier to record in reports")
    parser.add_argument("--provider", help="Provider identifier to record in reports")
    parser.add_argument("--adapter-version", help="Version of your adapter implementation")


def main() -> None:
    parser = argparse.ArgumentParser(prog="vn-sme-bench")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("list", help="List implemented payment scenarios")
    run_parser = subparsers.add_parser("run", help="Run one task")
    run_parser.add_argument("task_id", choices=sorted(TASKS))
    run_parser.add_argument("--seed", type=int, default=0)
    run_parser.add_argument("--trial", type=int, default=1, help="Trial number to pass to the adapter")
    _add_agent_options(run_parser)

    suite_parser = subparsers.add_parser("suite", help="Run an agent over a task suite")
    suite_parser.add_argument("--task", dest="task_ids", nargs="+", choices=sorted(TASKS))
    suite_parser.add_argument("--trials", type=int, default=1)
    suite_parser.add_argument("--seed", type=int, default=0)
    _add_agent_options(suite_parser)

    workflow = subparsers.add_parser("workflow", help="Validate, run and compare declarative workflow packs")
    workflow_commands = workflow.add_subparsers(dest="workflow_command", required=True)
    validate = workflow_commands.add_parser("validate", help="Validate a pack and list its tasks")
    validate.add_argument("--pack", type=Path, help="Path to a workflow pack JSON file")
    workflow_suite = workflow_commands.add_parser("suite", help="Run an agent against a workflow pack")
    workflow_suite.add_argument("--pack", type=Path, help="Path to a workflow pack JSON file")
    workflow_suite.add_argument("--task", dest="task_ids", nargs="+")
    workflow_suite.add_argument("--trials", type=int, default=1)
    workflow_suite.add_argument("--seed", type=int, default=0)
    workflow_suite.add_argument("--agent-command", required=True, metavar="EXECUTABLE")
    workflow_suite.add_argument("--agent-arg", action="append", default=[])
    workflow_suite.add_argument("--timeout", type=float)
    workflow_suite.add_argument("--max-tool-calls", type=int)
    workflow_suite.add_argument("--agent-id", help="Agent revision to record")
    gate = workflow_commands.add_parser("gate", help="Reject regressions against a saved baseline")
    gate.add_argument("baseline", type=Path)
    gate.add_argument("candidate", type=Path)
    gate.add_argument("--min-pass-rate", type=float, default=1.0)
    gate.add_argument(
        "--min-dimension-rate", action="append", default=[], metavar="NAME=RATE",
        help="Require this dimension's pass rate to meet RATE; repeat for multiple dimensions",
    )

    args = parser.parse_args()
    if args.command == "workflow":
        try:
            _run_workflow_command(args)
        except (OSError, TypeError, ValueError) as exc:
            parser.error(str(exc))
        return

    if args.command == "list":
        for task_id, task in TASKS.items():
            print(f"{task_id}  {task['title']}")
        return

    try:
        if args.agent_command is not None:
            agent = _stdio_agent(args)
            model, provider = args.model, args.provider
            adapter_version = args.adapter_version or PROTOCOL
        else:
            if args.agent_arg or any(getattr(args, option) is not None for option in (
                "timeout", "max_tool_calls", "model", "provider", "adapter_version",
            )):
                parser.error("external agent options require --agent-command")
            agent = run_reference_agent
            model, provider = "reference-agent", "builtin"
            adapter_version = "callable-v1"

        if args.command == "run":
            env, report = run_agent_task(
                args.task_id, agent, trial=args.trial, seed=args.seed, model=model, provider=provider,
                adapter_version=adapter_version,
            )
            with closing(env):
                output = report.to_dict()
            passed = report.passed
            infrastructure_error = report.run_manifest["infrastructure_error"] is not None
        else:
            output = run_benchmark(
                agent, task_ids=args.task_ids, trials=args.trials, seed=args.seed,
                model=model, provider=provider, adapter_version=adapter_version,
            )
            passed = output["passed_runs"] == output["total_runs"]
            infrastructure_error = output["infrastructure_error_runs"] > 0
    except (KeyError, ValueError) as exc:
        parser.error(str(exc))

    print(json.dumps(output, ensure_ascii=False, indent=2))
    if infrastructure_error:
        raise SystemExit(2)
    if not passed:
        raise SystemExit(1)


def _stdio_agent(args: argparse.Namespace) -> StdioAgent:
    return StdioAgent(
        (args.agent_command, *args.agent_arg),
        timeout_seconds=60.0 if args.timeout is None else args.timeout,
        max_tool_calls=40 if args.max_tool_calls is None else args.max_tool_calls,
    )


def _parse_dimension_rates(values: list[str]) -> dict[str, float]:
    rates = {}
    for value in values:
        name, separator, amount = value.partition("=")
        if not separator or not name or name != name.strip():
            raise ValueError("dimension thresholds must use NAME=RATE")
        if name in rates:
            raise ValueError(f"duplicate threshold for dimension {name!r}")
        try:
            rates[name] = float(amount)
        except ValueError as exc:
            raise ValueError(f"invalid pass rate for dimension {name!r}: {amount!r}") from exc
    return rates


def _run_workflow_command(args: argparse.Namespace) -> None:
    if args.workflow_command == "gate":
        output = compare_reports(
            read_json(args.baseline.read_text(encoding="utf-8")),
            read_json(args.candidate.read_text(encoding="utf-8")),
            min_pass_rate=args.min_pass_rate,
            min_dimension_rates=_parse_dimension_rates(args.min_dimension_rate),
        )
        status = 0 if output["passed"] else 1
    else:
        pack = WorkflowPack.load(args.pack)
        if args.workflow_command == "validate":
            output = {
                "pack": pack.identity,
                "tasks": [
                    {"id": task["id"], "title": task["title"], "critical": task["critical"]}
                    for task in pack.tasks.values()
                ],
            }
            status = 0
        else:
            output = run_workflow_suite(
                pack, _stdio_agent(args), task_ids=args.task_ids, trials=args.trials,
                seed=args.seed, agent_id=args.agent_id,
            )
            summary = output["summary"]
            if summary["infrastructure_errors"]:
                status = 2
            else:
                status = 0 if summary["passed_runs"] == summary["total_runs"] else 1
    print(json.dumps(output, ensure_ascii=False, indent=2))
    if status:
        raise SystemExit(status)


if __name__ == "__main__":
    main()
