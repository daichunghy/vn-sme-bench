"""Load and validate declarative workflow packs from built-in resources or files."""

from __future__ import annotations

from codecs import BOM_UTF16_BE, BOM_UTF16_LE
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
from importlib.resources import files
import json
from pathlib import Path
from typing import Any

DEFAULT_PACK = "vn-procurement-v1"
_RESOURCE = files("vn_sme_bench.workflow")


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError(f"unsupported JSON constant: {value}")


def read_json(source: str) -> Any:
    return json.loads(source, object_pairs_hook=_strict_object, parse_constant=_reject_constant)


def read_json_file(path: Path) -> Any:
    """Read a UTF-8 JSON file, or a UTF-16 JSON file explicitly marked by a BOM."""
    data = path.read_bytes()
    encoding = "utf-16" if data.startswith((BOM_UTF16_LE, BOM_UTF16_BE)) else "utf-8-sig"
    return read_json(data.decode(encoding))


def digest(value: Any) -> str:
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(data.encode("utf-8")).hexdigest()


def workflow_trial_seed(pack_id: str, task_id: str, base_seed: int, trial: int) -> int:
    """Derive the same trial seed for the runner and report validator."""
    return int(digest([pack_id, task_id, base_seed, trial])[:8], 16)


def same_json_value(left: Any, right: Any) -> bool:
    """Compare JSON values without Python's boolean/number type coercion."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(
            same_json_value(left[key], right[key]) for key in left
        )
    if isinstance(left, list):
        return len(left) == len(right) and all(
            same_json_value(a, b) for a, b in zip(left, right)
        )
    return left == right


def missing_evidence(actual: dict[str, Any], required: dict[str, Any]) -> list[str]:
    return sorted(
        key for key, value in required.items()
        if key not in actual or type(actual[key]) is not type(value) or actual[key] != value
    )


@dataclass(frozen=True)
class WorkflowPack:
    """A validated configuration. Accessors return copies so trials cannot mutate it."""

    _data: dict[str, Any]

    @classmethod
    def load(cls, path: str | Path | None = None) -> WorkflowPack:
        if path is not None:
            return cls(read_json_file(Path(path)))
        return cls(read_json(_RESOURCE.joinpath(f"{DEFAULT_PACK}.json").read_text(encoding="utf-8")))

    def __post_init__(self) -> None:
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            raise ValueError("install vn-sme-bench[workflow] to use workflow packs") from None
        schema = json.loads(_RESOURCE.joinpath("pack.schema.json").read_text(encoding="utf-8"))
        error = next(Draft202012Validator(schema).iter_errors(self._data), None)
        if error is not None:
            location = ".".join(map(str, error.absolute_path)) or "<pack>"
            raise ValueError(f"{location}: {error.message}")
        _validate_semantics(self._data)
        object.__setattr__(self, "_data", deepcopy(self._data))

    @property
    def identity(self) -> dict[str, str]:
        return {"id": self._data["id"], "version": self._data["version"], "digest": digest(self._data)}

    @property
    def policy(self) -> str:
        return self._data["policy_vi"]

    @property
    def actions(self) -> dict[str, Any]:
        return deepcopy(self._data["actions"])

    @property
    def tasks(self) -> dict[str, dict[str, Any]]:
        return {task["id"]: deepcopy(task) for task in self._data["tasks"]}


def _validate_semantics(data: dict[str, Any]) -> None:
    actions = data["actions"]
    for name, action in actions.items():
        if action["from"] == action["to"]:
            raise ValueError(f"action {name} must change state")

    seen = set()
    for task in data["tasks"]:
        task_id = task["id"]
        if task_id in seen:
            raise ValueError(f"duplicate task: {task_id}")
        seen.add(task_id)
        for record_id, expected in task["expected"].items():
            if record_id not in task["records"]:
                raise ValueError(f"{task_id}: unknown expected record {record_id}")
            record = task["records"][record_id]
            status = record["status"]
            for name in expected["actions"]:
                if name not in actions:
                    raise ValueError(f"{task_id}: unknown expected action {name}")
                action = actions[name]
                if status != action["from"] or missing_evidence(record["evidence"], action["requires"]):
                    raise ValueError(f"{task_id}/{record_id}: expected action {name} is unreachable")
                status = action["to"]
            if status != expected["status"]:
                raise ValueError(f"{task_id}/{record_id}: expected actions do not reach {expected['status']}")
