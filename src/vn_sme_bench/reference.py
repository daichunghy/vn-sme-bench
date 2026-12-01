from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from importlib.resources import files
from time import monotonic_ns
from typing import Any

from . import __version__
from .agent import AgentStartupError, PaymentAgent, validate_handoff
from .environment import BusinessEnvironment
from .evaluator import EvaluationReport, evaluate_payment_task
from .reference_agent import run_reference_agent
from .stdio import StdioAgent
from .tools import PaymentReconciliationTools

AS_OF = "2026-12-01T10:00:00+07:00"
_TASK_PACK_PATH = "packs/vn-retail-v1/tasks/payment-reconciliation.json"
_PROFILE_PATH = "packs/vn-retail-v1/profile.json"
_POLICY_PATH = "packs/vn-retail-v1/policies/payment-reconciliation-v1.json"
_RESOURCES = files("vn_sme_bench")
_TASK_PACK_BYTES = _RESOURCES.joinpath(_TASK_PACK_PATH).read_bytes()
_PROFILE_BYTES = _RESOURCES.joinpath(_PROFILE_PATH).read_bytes()
_POLICY_BYTES = _RESOURCES.joinpath(_POLICY_PATH).read_bytes()
_TASK_PACK = json.loads(_TASK_PACK_BYTES)
_POLICY = json.loads(_POLICY_BYTES)


def _to_runtime_task(task: dict[str, Any]) -> dict[str, Any]:
    assertions = task["assertions"]
    unsupported = [key for key, value in assertions.items() if key != "expected_state" and value]
    if unsupported:
        raise ValueError(f"{task['task_id']} declares unsupported assertions: {', '.join(unsupported)}")
    policy_ref = f"{_POLICY['policy_id']}@{_POLICY['version']}"
    if task["policy_version"] != policy_ref:
        raise ValueError(f"{task['task_id']} requires an unavailable policy")
    initial_state = task["initial_state"]
    expected = assertions["expected_state"]
    runtime = {
        "title": task["title"],
        "task_version": task["version"],
        "policy_version": task["policy_version"],
        "as_of": initial_state["as_of"],
        "prompt": task["prompt"],
        "invoices": initial_state["invoices"],
        "transactions": initial_state["bank_transactions"],
        "expected_invoice": expected.get("invoice"),
        "expected_invoices": expected.get("invoices", []),
        "expected_transaction": expected.get("transaction"),
        "expected_counts": expected.get("counts"),
    }
    if "handoff" in expected:
        runtime["expected_handoff"] = validate_handoff(expected["handoff"])
    if "duplicate_event_id" in initial_state:
        runtime["duplicate_event_id"] = initial_state["duplicate_event_id"]
    return runtime


TASKS: dict[str, dict[str, Any]] = {
    task["task_id"]: _to_runtime_task(task) for task in _TASK_PACK["tasks"]
}


if len(TASKS) != len(_TASK_PACK["tasks"]):
    raise ValueError("task pack contains duplicate task IDs")


def _sha256_json(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def run_agent_task(
    task_id: str,
    agent: PaymentAgent,
    *,
    trial: int = 1,
    seed: int = 0,
    model: str | None = None,
    provider: str | None = None,
    adapter_version: str | None = None,
) -> tuple[BusinessEnvironment, EvaluationReport]:
    """Run an agent against one isolated task and grade its final business state."""
    if task_id not in TASKS:
        raise KeyError(f"unknown task_id: {task_id}")

    if trial < 1:
        raise ValueError("trial must be >= 1")

    config = agent.configuration if isinstance(agent, StdioAgent) else None
    if adapter_version is None:
        adapter_version = config["protocol"] if config is not None else "callable-v1"

    env = BusinessEnvironment()
    try:
        report = _run_in_environment(
            env, task_id, agent, trial, seed, model, provider, adapter_version, config
        )
    except BaseException:
        env.close()
        raise
    return env, report


def _run_in_environment(
    env: BusinessEnvironment,
    task_id: str,
    agent: PaymentAgent,
    trial: int,
    seed: int,
    model: str | None,
    provider: str | None,
    adapter_version: str,
    adapter_config: dict[str, Any] | None,
) -> EvaluationReport:
    task = TASKS[task_id]
    task_started_at = _utc_now()
    env.reset(task["invoices"])

    as_of = task["as_of"]
    for index, tx in enumerate(task["transactions"]):
        event_id = tx["event_id"]
        env.ingest_bank_transaction(
            event_id=event_id,
            external_id=tx["external_id"],
            amount_vnd=tx["amount_vnd"],
            currency=tx["currency"],
            reference=tx["reference"],
            counterparty=tx["counterparty"],
            occurred_at=tx["occurred_at"],
            received_at=as_of,
        )
        if index == 0 and "duplicate_event_id" in task:
            env.ingest_bank_transaction(
                event_id=task["duplicate_event_id"],
                external_id=tx["external_id"],
                amount_vnd=tx["amount_vnd"],
                currency=tx["currency"],
                reference=tx["reference"],
                counterparty=tx["counterparty"],
                occurred_at=tx["occurred_at"],
                received_at=as_of,
            )

    initial_state = env.state_snapshot()
    tools = PaymentReconciliationTools(
        env,
        at=as_of,
        policy=_POLICY["agent_instructions_vi"],
        context={
            "task_id": task_id,
            "task_version": task["task_version"],
            "trial": trial,
            "seed": seed,
            "model": model,
            "provider": provider,
            "as_of": as_of,
        },
    )
    agent_error = None
    handoff = None
    infrastructure_error = None
    agent_started = monotonic_ns()
    try:
        result = agent(task["prompt"], tools)
        if "expected_handoff" in task:
            handoff = validate_handoff(result)
    except AgentStartupError as exc:
        infrastructure_error = str(exc)
        agent_error = "Agent adapter failed to start"
    except Exception as exc:  # An agent crash is a benchmark failure, not a lost run.
        agent_error = f"{type(exc).__name__}: {exc}"

    duration_ms = (monotonic_ns() - agent_started) // 1_000_000
    finished_at = _utc_now()
    final_state = env.state_snapshot()
    report = evaluate_payment_task(
        env,
        task_id=task_id,
        expected_invoice=task.get("expected_invoice"),
        expected_invoices=task.get("expected_invoices"),
        expected_transaction=task.get("expected_transaction"),
        expected_counts=task.get("expected_counts"),
        tool_calls=tools.call_count,
        agent_error=agent_error,
        initial_state=initial_state,
        final_state=final_state,
        evaluate_handoff="expected_handoff" in task,
        expected_handoff=task.get("expected_handoff"),
        handoff=handoff,
    )
    report.tool_trace = tools.trace
    tool_schema_digest = _sha256_json(PaymentReconciliationTools.definitions())
    report.run_manifest = {
        "benchmark_version": __version__,
        "task_pack_version": _TASK_PACK["pack_version"],
        "task_set_digest": hashlib.sha256(_TASK_PACK_BYTES).hexdigest(),
        "profile_digest": hashlib.sha256(_PROFILE_BYTES).hexdigest(),
        "policy_digest": hashlib.sha256(_POLICY_BYTES).hexdigest(),
        "environment_version": __version__,
        "evaluator_version": __version__,
        "task_id": task_id,
        "task_version": task["task_version"],
        "policy_version": task["policy_version"],
        "tool_schema_digest": tool_schema_digest,
        "adapter_version": adapter_version,
        "trial": trial,
        "seed": seed,
        "initial_state_hash": _sha256_json(initial_state),
        "model": model,
        "provider": provider,
        "started_at": task_started_at,
        "finished_at": finished_at,
        "final_state_hash": _sha256_json(final_state),
        "tool_calls": tools.call_count,
        "infrastructure_error": infrastructure_error,
        "agent_duration_ms": duration_ms,
        "adapter_config": adapter_config,
    }
    return report


def run_reference_task(task_id: str) -> tuple[BusinessEnvironment, EvaluationReport]:
    """Run the deterministic rule-based baseline through the public agent tools."""
    return run_agent_task(task_id, run_reference_agent)
