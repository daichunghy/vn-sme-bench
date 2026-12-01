from __future__ import annotations

import argparse
import json
from contextlib import closing

from .benchmark import run_benchmark
from .reference import TASKS, run_agent_task
from .reference_agent import run_reference_agent
from .stdio import PROTOCOL, StdioAgent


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

    args = parser.parse_args()

    if args.command == "list":
        for task_id, task in TASKS.items():
            print(f"{task_id}  {task['title']}")
        return

    try:
        if args.agent_command is not None:
            agent = StdioAgent(
                (args.agent_command, *args.agent_arg),
                timeout_seconds=60.0 if args.timeout is None else args.timeout,
                max_tool_calls=40 if args.max_tool_calls is None else args.max_tool_calls,
            )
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


if __name__ == "__main__":
    main()
