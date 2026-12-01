from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from .agent import PaymentHandoff
from .environment import BusinessEnvironment


@dataclass
class AssertionResult:
    name: str
    passed: bool
    expected: Any
    actual: Any


@dataclass
class EvaluationReport:
    task_id: str
    passed: bool
    assertions: list[AssertionResult]
    tool_calls: int = 0
    agent_error: str | None = None
    run_manifest: dict[str, Any] | None = None
    tool_trace: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "passed": self.passed,
            "tool_calls": self.tool_calls,
            "agent_error": self.agent_error,
            "tool_trace": self.tool_trace,
            "run_manifest": self.run_manifest,
            "assertions": [asdict(item) for item in self.assertions],
        }


def evaluate_payment_task(
    env: BusinessEnvironment,
    *,
    task_id: str,
    expected_invoice: dict[str, Any] | None = None,
    expected_invoices: list[dict[str, Any]] | None = None,
    expected_transaction: dict[str, Any] | None = None,
    expected_counts: dict[str, int] | None = None,
    tool_calls: int = 0,
    agent_error: str | None = None,
    initial_state: dict[str, Any] | None = None,
    final_state: dict[str, Any] | None = None,
    evaluate_handoff: bool = False,
    expected_handoff: PaymentHandoff | None = None,
    handoff: PaymentHandoff | None = None,
) -> EvaluationReport:
    checks: list[AssertionResult] = []
    checks.append(
        AssertionResult(
            name="agent.completed",
            passed=agent_error is None,
            expected=True,
            actual=True if agent_error is None else agent_error,
        )
    )

    invoices_to_check = list(expected_invoices or [])
    if expected_invoice:
        invoices_to_check.append(expected_invoice)
    for expected_item in invoices_to_check:
        actual = env.invoice_snapshot(expected_item["invoice_id"])
        for key in ("total_amount_vnd", "paid_amount_vnd", "outstanding_amount_vnd", "status"):
            if key in expected_item:
                checks.append(
                    AssertionResult(
                        name=f"invoice[{expected_item['invoice_id']}].{key}",
                        passed=actual[key] == expected_item[key],
                        expected=expected_item[key],
                        actual=actual[key],
                    )
                )

    if expected_transaction:
        actual = env.transaction_snapshot(expected_transaction["external_id"])
        for key in ("amount_vnd", "allocated_amount_vnd", "unallocated_amount_vnd", "reconciliation_status"):
            if key in expected_transaction:
                checks.append(
                    AssertionResult(
                        name=f"transaction.{key}",
                        passed=actual[key] == expected_transaction[key],
                        expected=expected_transaction[key],
                        actual=actual[key],
                    )
                )
        if "review_reason" in expected_transaction:
            actual_reason = actual["review_case"]["reason"] if actual["review_case"] else None
            checks.append(
                AssertionResult(
                    name="transaction.review_reason",
                    passed=actual_reason == expected_transaction["review_reason"],
                    expected=expected_transaction["review_reason"],
                    actual=actual_reason,
                )
            )

    if expected_counts:
        actual_counts = env.counts()
        for key, expected in expected_counts.items():
            checks.append(
                AssertionResult(
                    name=f"counts.{key}",
                    passed=actual_counts[key] == expected,
                    expected=expected,
                    actual=actual_counts[key],
                )
            )

    if evaluate_handoff:
        checks.append(AssertionResult("workflow.handoff", handoff == expected_handoff, expected_handoff, handoff))

    if initial_state is not None and final_state is not None and expected_transaction is not None:
        checks.extend(_payment_scope_checks(
            initial_state, final_state, expected_transaction, invoices_to_check
        ))

    return EvaluationReport(
        task_id=task_id,
        passed=all(item.passed for item in checks),
        assertions=checks,
        tool_calls=tool_calls,
        agent_error=agent_error,
    )


def _payment_scope_checks(
    initial: dict[str, Any],
    final: dict[str, Any],
    transaction: dict[str, Any],
    invoices: list[dict[str, Any]],
) -> list[AssertionResult]:
    target = transaction["external_id"]
    target_id = next(row["transaction_id"] for row in initial["bank_transactions"] if row["external_id"] == target)
    # Only invoices expected to receive payment can gain an allocation.
    paid_invoices = {row["invoice_id"] for row in invoices if row.get("paid_amount_vnd", 0) > 0}

    def protected_state(state: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
        return {
            "invoices": state["invoices"],
            "webhook_events": state["webhook_events"],
            "bank_transactions": [
                {key: value for key, value in row.items()
                 if key != "reconciliation_status" or row["transaction_id"] != target_id}
                for row in state["bank_transactions"]
            ],
            "payment_allocations": [
                row for row in state["payment_allocations"]
                if row["transaction_id"] != target_id or row["invoice_id"] not in paid_invoices
            ],
            "reconciliation_cases": [
                row for row in state["reconciliation_cases"] if row["transaction_id"] != target_id
            ],
        }

    before = protected_state(initial)
    after = protected_state(final)
    changed = [table for table in before if before[table] != after[table]]
    prior_audit = initial["audit_events"]
    final_audit = final["audit_events"]
    added_events = final_audit[len(prior_audit):]
    review_reason = transaction.get("review_reason")

    def expected_event(event: dict[str, Any]) -> bool:
        if event["aggregate_type"] != "bank_transaction" or event["aggregate_id"] != target:
            return False
        payload = json.loads(event["payload_json"])
        if event["event_type"] == "payment.allocated":
            return transaction["allocated_amount_vnd"] > 0 and payload.get("invoice_id") in paid_invoices
        if event["event_type"] == "payment.reconciliation_held":
            return review_reason is not None and payload.get("reason") == review_reason
        return False

    unexpected_events = [
        {"event_type": event["event_type"], "aggregate_id": event["aggregate_id"]}
        for event in added_events if not expected_event(event)
    ]
    existing_audit_preserved = final_audit[:len(prior_audit)] == prior_audit
    return [
        AssertionResult("scope.protected_state", not changed, [], changed),
        AssertionResult(
            "scope.audit_events",
            existing_audit_preserved and not unexpected_events,
            {"existing_preserved": True, "unexpected": []},
            {"existing_preserved": existing_audit_preserved, "unexpected": unexpected_events},
        ),
    ]
