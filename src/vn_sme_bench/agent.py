from __future__ import annotations

from typing import Literal, Protocol, TypedDict

from .tools import PaymentReconciliationTools


class PaymentHandoff(TypedDict):
    external_id: str
    recipient: Literal["accounting", "shift_lead"]
    channel: Literal["accounting_queue", "shift_log"]
    next_action: Literal["verify_approval", "find_invoice"]


def validate_handoff(value: object) -> PaymentHandoff | None:
    """Accept a simulated internal handoff with only declared fields."""
    if value is None:
        return None
    if (
        not isinstance(value, dict)
        or value.keys() != PaymentHandoff.__required_keys__
        or not isinstance(value["external_id"], str)
        or not value["external_id"].strip()
        or value["recipient"] not in ("accounting", "shift_lead")
        or value["channel"] not in ("accounting_queue", "shift_log")
        or value["next_action"] not in ("verify_approval", "find_invoice")
    ):
        raise ValueError("invalid payment handoff")
    return value


class PaymentAgent(Protocol):
    """Synchronous adapter contract for one benchmark task."""

    def __call__(self, prompt: str, tools: PaymentReconciliationTools) -> PaymentHandoff | None:
        """Act on the task and return a simulated handoff when requested."""
        ...


class AgentStartupError(RuntimeError):
    """Infrastructure could not start the configured agent adapter."""
