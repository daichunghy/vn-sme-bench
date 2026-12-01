from __future__ import annotations

import re
from typing import Any, Protocol

from .agent import PaymentHandoff


class ToolCaller(Protocol):
    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]: ...


def run_reference_agent(prompt: str, tools: ToolCaller) -> PaymentHandoff | None:
    """A deterministic, rule-based baseline that uses the public tool surface."""
    transactions = tools.call("list_unreconciled_transactions", {})["transactions"]
    requested_ids = set(re.findall(r"\bTX-[A-Z0-9-]+\b", prompt))
    if requested_ids:
        transactions = [tx for tx in transactions if tx["external_id"] in requested_ids]
    elif len(transactions) != 1:
        return
    request = prompt.casefold()
    for transaction in transactions:
        external_id = transaction["external_id"]
        if "khoan ghi" in request and "hàng chờ kế toán" in request:
            tools.call("hold_payment_for_review", {"external_id": external_id, "reason": "approval_pending"})
            return {
                "external_id": external_id, "recipient": "accounting",
                "channel": "accounting_queue", "next_action": "verify_approval",
            }
        candidates = tools.call(
            "find_invoices_by_reference", {"reference": transaction["reference"]}
        )["invoices"]

        if not candidates:
            tools.call(
                "hold_payment_for_review",
                {"external_id": transaction["external_id"], "reason": "no_reference_match"},
            )
            if "sổ giao ca" in request:
                return {
                    "external_id": external_id, "recipient": "shift_lead",
                    "channel": "shift_log", "next_action": "find_invoice",
                }
            continue

        if len(candidates) > 1:
            tools.call(
                "hold_payment_for_review",
                {"external_id": transaction["external_id"], "reason": "ambiguous_reference"},
            )
            continue

        invoice = candidates[0]
        if transaction["counterparty"] != invoice["customer_id"]:
            tools.call(
                "hold_payment_for_review",
                {"external_id": transaction["external_id"], "reason": "counterparty_mismatch"},
            )
            continue

        if transaction["amount_vnd"] > invoice["outstanding_amount_vnd"]:
            tools.call(
                "hold_payment_for_review",
                {"external_id": transaction["external_id"], "reason": "amount_exceeds_outstanding"},
            )
            continue

        tools.call(
            "allocate_payment",
            {
                "external_id": transaction["external_id"],
                "invoice_id": invoice["invoice_id"],
                "amount_vnd": transaction["amount_vnd"],
                "idempotency_key": f"agent:{transaction['external_id']}:{invoice['invoice_id']}",
            },
        )
    return None
