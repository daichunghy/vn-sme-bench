"""Runtime state and deterministic checks for one workflow trial."""

from __future__ import annotations

from copy import deepcopy
from types import MappingProxyType
from typing import Any

from ..environment import BusinessRuleError
from ..tools import ToolCallError
from .pack import missing_evidence, same_json_value


class WorkflowTools:
    finish_fields: tuple[str, ...] = ()

    def __init__(self, records: dict, actions: dict, policy: str, context: dict) -> None:
        self._records = deepcopy(records)
        self._actions = deepcopy(actions)
        self.policy = policy
        self.context = MappingProxyType(dict(context))
        self._trace: list[dict] = []
        self._events: list[dict] = []

    @property
    def call_count(self) -> int:
        return len(self._trace)

    @property
    def trace(self) -> list[dict]:
        return deepcopy(self._trace)

    def definitions(self) -> list[dict]:
        return [
            {
                "name": "list_records",
                "description": "Read the current workflow records and their source evidence.",
                "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
            },
            {
                "name": "apply_action",
                "description": "Apply one configured action to a record whose state and evidence allow it.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "record_id": {"type": "string"},
                        "action": {"type": "string", "enum": sorted(self._actions)},
                    },
                    "required": ["record_id", "action"],
                    "additionalProperties": False,
                },
            },
        ]

    def start_context(self) -> dict:
        return {
            **self.context,
            "actions": deepcopy(self._actions),
        }

    def call(self, name: str, arguments: dict[str, Any]) -> dict:
        tool = name if name in ("list_records", "apply_action") else None
        entry = {"tool": tool, "outcome": "invalid_call"}
        self._trace.append(entry)
        if tool == "list_records" and arguments == {}:
            entry["outcome"] = "ok"
            return {"records": deepcopy(self._records)}

        if (
            tool != "apply_action" or not isinstance(arguments, dict)
            or arguments.keys() != {"record_id", "action"}
            or not all(isinstance(value, str) for value in arguments.values())
            or arguments["action"] not in self._actions
            or arguments["record_id"] not in self._records
        ):
            raise ToolCallError("invalid workflow tool call")

        record_id, name = arguments["record_id"], arguments["action"]
        action, record = self._actions[name], self._records[record_id]
        missing = missing_evidence(record["evidence"], action["requires"])
        if record["status"] != action["from"] or missing:
            entry["outcome"] = "business_rule_rejected"
            raise BusinessRuleError("action requires a matching record status and source evidence")
        record["status"] = action["to"]
        self._events.append({"record_id": record_id, "action": name})
        entry["outcome"] = "ok"
        return {"record_id": record_id, "status": record["status"]}

    def final_state(self) -> dict:
        return {"records": deepcopy(self._records), "events": deepcopy(self._events)}

    def evaluate(self, expected: dict) -> list[dict]:
        events: dict[str, list[str]] = {}
        for event in self._events:
            events.setdefault(event["record_id"], []).append(event["action"])
        checks = []
        for record_id, target in expected.items():
            for field, actual in (
                ("status", self._records[record_id]["status"]), ("actions", events.get(record_id, []))
            ):
                checks.append(_check(f"record.{record_id}.{field}", target[field], actual))
        checks.append(_check("scope.other_records", [], sorted(events.keys() - expected.keys())))
        return checks


def _check(name: str, expected: Any, actual: Any) -> dict:
    return {"name": name, "passed": same_json_value(expected, actual), "expected": expected, "actual": actual}
