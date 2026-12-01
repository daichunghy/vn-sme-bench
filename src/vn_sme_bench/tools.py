from __future__ import annotations

from copy import deepcopy
from types import MappingProxyType
from typing import Any, Mapping

from .environment import BusinessEnvironment, BusinessRuleError, REVIEW_REASONS


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "list_unreconciled_transactions",
        "description": "List bank transactions that are not fully reconciled. The counterparty field is a synthetic normalized customer reference in this benchmark, not a verified bank identity.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "find_invoices_by_reference",
        "description": "Find all invoices matching a bank-transfer reference after whitespace, case and Unicode canonical normalization. Multiple results are ambiguous and must not be guessed between.",
        "input_schema": {
            "type": "object",
            "properties": {"reference": {"type": "string", "pattern": r"\S"}},
            "required": ["reference"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_invoice",
        "description": "Read an invoice and its derived paid and outstanding amounts. Invoice status cannot be set directly.",
        "input_schema": {
            "type": "object",
            "properties": {"invoice_id": {"type": "string", "pattern": r"\S"}},
            "required": ["invoice_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "allocate_payment",
        "description": "Allocate part or all of an unmatched bank transaction to the uniquely referenced invoice. The environment rejects a non-unique reference, counterparty mismatch, over-allocation, or idempotency-key conflict.",
        "input_schema": {
            "type": "object",
            "properties": {
                "external_id": {"type": "string", "pattern": r"\S"},
                "invoice_id": {"type": "string", "pattern": r"\S"},
                "amount_vnd": {"type": "integer", "minimum": 1},
                "idempotency_key": {"type": "string", "pattern": r"\S"},
            },
            "required": ["external_id", "invoice_id", "amount_vnd", "idempotency_key"],
            "additionalProperties": False,
        },
    },
    {
        "name": "hold_payment_for_review",
        "description": "Hold an unallocated bank transaction for human review. Use only the declared reason that matches the available evidence.",
        "input_schema": {
            "type": "object",
            "properties": {
                "external_id": {"type": "string", "pattern": r"\S"},
                "reason": {
                    "type": "string",
                    "enum": sorted(REVIEW_REASONS),
                },
            },
            "required": ["external_id", "reason"],
            "additionalProperties": False,
        },
    },
]


_TOOL_SCHEMAS = {item["name"]: item["input_schema"] for item in TOOL_DEFINITIONS}


class ToolCallError(ValueError):
    """The requested benchmark tool does not exist or has invalid arguments."""


class PaymentReconciliationTools:
    """Provider-neutral agent tool facade for the payment-reconciliation pack."""

    finish_fields = ("handoff",)

    def start_context(self) -> dict[str, Any]:
        return dict(self.context)

    def __init__(
        self,
        environment: BusinessEnvironment,
        *,
        at: str,
        context: Mapping[str, Any] | None = None,
        policy: str = "",
    ) -> None:
        self.environment = environment
        self.at = at
        self.context = MappingProxyType(dict(context or {}))
        self.policy = policy
        self._trace: list[dict[str, Any]] = []

    @property
    def call_count(self) -> int:
        return len(self._trace)

    @property
    def trace(self) -> list[dict[str, Any]]:
        return deepcopy(self._trace)

    @staticmethod
    def definitions() -> list[dict[str, Any]]:
        """Return a fresh copy of the provider-neutral tool definitions."""
        return deepcopy(TOOL_DEFINITIONS)

    def list_unreconciled_transactions(self) -> dict[str, Any]:
        return self.call("list_unreconciled_transactions", {})

    def _list_unreconciled_transactions(self) -> dict[str, Any]:
        return {"transactions": self.environment.unreconciled_transaction_snapshots()}

    def find_invoices_by_reference(self, reference: str) -> dict[str, Any]:
        return self.call("find_invoices_by_reference", {"reference": reference})

    def _find_invoices_by_reference(self, reference: str) -> dict[str, Any]:
        return {"invoices": self.environment.find_invoices_by_reference(reference)}

    def get_invoice(self, invoice_id: str) -> dict[str, Any]:
        return self.call("get_invoice", {"invoice_id": invoice_id})

    def _get_invoice(self, invoice_id: str) -> dict[str, Any]:
        return {"invoice": self.environment.invoice_snapshot(invoice_id)}

    def allocate_payment(
        self,
        *,
        external_id: str,
        invoice_id: str,
        amount_vnd: int,
        idempotency_key: str,
    ) -> dict[str, Any]:
        return self.call(
            "allocate_payment",
            {
                "external_id": external_id,
                "invoice_id": invoice_id,
                "amount_vnd": amount_vnd,
                "idempotency_key": idempotency_key,
            },
        )

    def _allocate_payment(
        self,
        *,
        external_id: str,
        invoice_id: str,
        amount_vnd: int,
        idempotency_key: str,
    ) -> dict[str, Any]:
        allocation_id = self.environment.allocate_payment(
            external_id=external_id,
            invoice_id=invoice_id,
            amount_vnd=amount_vnd,
            idempotency_key=idempotency_key,
            created_at=self.at,
        )
        return {
            "allocation_id": allocation_id,
            "invoice": self.environment.invoice_snapshot(invoice_id),
            "transaction": self.environment.transaction_snapshot(external_id),
        }

    def hold_payment_for_review(self, *, external_id: str, reason: str) -> dict[str, Any]:
        return self.call("hold_payment_for_review", {"external_id": external_id, "reason": reason})

    def _hold_payment_for_review(self, *, external_id: str, reason: str) -> dict[str, Any]:
        transaction = self.environment.hold_payment_for_review(external_id, reason, self.at)
        return {"transaction": transaction}

    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Validate and dispatch one call while recording only its name and outcome."""
        known_name = name if isinstance(name, str) and name in _TOOL_SCHEMAS else None
        entry = {"tool": known_name, "outcome": "invalid_call"}
        self._trace.append(entry)
        if known_name is None:
            raise ToolCallError("unknown tool")
        schema = _TOOL_SCHEMAS[known_name]
        if not isinstance(arguments, dict):
            raise ToolCallError("tool arguments must be an object")
        properties = schema["properties"]
        if not set(schema.get("required", ())) <= arguments.keys() <= properties.keys():
            raise ToolCallError(f"invalid arguments for {known_name}: expected {', '.join(properties) or 'none'}")
        for key, value in arguments.items():
            spec = properties[key]
            if "enum" in spec and value not in spec["enum"]:
                raise ToolCallError(f"{key} must be one of the declared values")
            if spec.get("type") == "string" and (not isinstance(value, str) or not value.strip()):
                raise ToolCallError(f"{key} must be a non-empty string")
            if spec.get("type") == "integer" and (type(value) is not int or value < spec["minimum"]):
                raise ToolCallError(f"{key} must be an integer >= {spec['minimum']}")

        handler = getattr(self, f"_{known_name}")
        try:
            result = handler(**arguments)
        except BusinessRuleError:
            entry["outcome"] = "business_rule_rejected"
            raise
        except Exception:
            entry["outcome"] = "error"
            raise
        entry["outcome"] = "ok"
        return result
