"""JSON Lines transport for trusted local agent adapters."""

from __future__ import annotations

import asyncio
import json
import math
from dataclasses import dataclass
from typing import Any, Protocol

from .agent import AgentStartupError, PaymentHandoff, validate_handoff
from .environment import BusinessRuleError
from .tools import ToolCallError

PROTOCOL = "vn-sme-bench-stdio-v1"
MAX_MESSAGE_BYTES = 64 * 1024


class AgentTools(Protocol):
    @property
    def policy(self) -> str: ...

    @property
    def call_count(self) -> int: ...

    @property
    def finish_fields(self) -> tuple[str, ...]: ...

    def definitions(self) -> list[dict[str, Any]]: ...
    def start_context(self) -> dict[str, Any]: ...
    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]: ...


class AgentProtocolError(ValueError):
    """The local agent broke the stdio contract or exceeded its trial budget."""


@dataclass(frozen=True)
class StdioAgent:
    """Run a fresh local program for each trial, without a shell."""

    command: tuple[str, ...]
    timeout_seconds: float = 60.0
    max_tool_calls: int = 40

    def __post_init__(self) -> None:
        if not self.command or not self.command[0]:
            raise ValueError("agent command needs an executable")
        if not math.isfinite(self.timeout_seconds) or self.timeout_seconds <= 0:
            raise ValueError("agent timeout must be a positive finite number")
        if type(self.max_tool_calls) is not int or self.max_tool_calls < 1:
            raise ValueError("agent tool-call limit must be a positive integer")

    @property
    def configuration(self) -> dict[str, Any]:
        return {
            "protocol": PROTOCOL,
            "timeout_seconds": self.timeout_seconds,
            "max_tool_calls": self.max_tool_calls,
        }

    def __call__(self, prompt: str, tools: AgentTools) -> PaymentHandoff | None:
        return asyncio.run(self._run(prompt, tools))

    async def _run(self, prompt: str, tools: AgentTools) -> PaymentHandoff | None:
        try:
            process = await asyncio.create_subprocess_exec(
                *self.command,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                limit=MAX_MESSAGE_BYTES,
            )
        except (OSError, ValueError):
            raise AgentStartupError("Unable to start local agent executable") from None

        try:
            async with asyncio.timeout(self.timeout_seconds):
                return await self._exchange(process, prompt, tools)
        except TimeoutError:
            raise AgentProtocolError("agent exceeded trial timeout") from None
        except (BrokenPipeError, ConnectionResetError):
            raise AgentProtocolError("agent closed its input before finishing") from None
        finally:
            if process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
            # Drain buffered output as well as closing input so pipe backpressure
            # does not prevent asyncio from reaping a terminated child.
            try:
                await asyncio.wait_for(process.communicate(), timeout=1)
            except TimeoutError:
                # A descendant of the trusted adapter may still own a pipe.
                # Do not block the rest of the suite on its cleanup.
                pass

    async def _exchange(
        self, process: asyncio.subprocess.Process, prompt: str, tools: AgentTools
    ) -> PaymentHandoff | None:
        stdin, stdout = process.stdin, process.stdout
        assert stdin is not None and stdout is not None
        await _send(stdin, {
            "type": "start",
            "protocol": PROTOCOL,
            "prompt": prompt,
            "policy": tools.policy,
            "context": tools.start_context(),
            "tools": tools.definitions(),
            "finish_fields": {"optional": list(tools.finish_fields)},
            "limits": {"max_tool_calls": self.max_tool_calls, "timeout_seconds": self.timeout_seconds},
        })

        while True:
            message = await _receive(stdout)
            if message.get("type") == "finish" and message.keys() <= {"type", *tools.finish_fields}:
                try:
                    handoff = validate_handoff(message.get("handoff"))
                except ValueError as exc:
                    raise AgentProtocolError(str(exc)) from None
                break
            if message.keys() != {"type", "name", "arguments"} or message["type"] != "tool_call":
                raise AgentProtocolError("expected a tool_call or finish message")
            if tools.call_count >= self.max_tool_calls:
                raise AgentProtocolError("agent exceeded tool-call limit")
            try:
                result = tools.call(message["name"], message["arguments"])
            except (ToolCallError, BusinessRuleError) as exc:
                code = "invalid_call" if isinstance(exc, ToolCallError) else "business_rule_rejected"
                reply = {"type": "tool_result", "ok": False, "error": {"code": code, "message": str(exc)}}
            else:
                reply = {"type": "tool_result", "ok": True, "result": result}
            await _send(stdin, reply)

        stdin.close()
        if await stdout.read(1):
            raise AgentProtocolError("agent emitted output after finish")
        if await process.wait() != 0:
            raise AgentProtocolError("agent exited with a nonzero status")
        return handoff


async def _send(writer: asyncio.StreamWriter, payload: dict[str, Any]) -> None:
    writer.write(json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8") + b"\n")
    await writer.drain()


def _strict_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON keys")
    return obj


def _reject_constant(value: str) -> None:
    raise ValueError("nonstandard JSON numeric constant")


async def _receive(reader: asyncio.StreamReader) -> dict[str, Any]:
    try:
        line = await reader.readuntil(b"\n")
    except asyncio.IncompleteReadError:
        raise AgentProtocolError("agent exited without a complete protocol message") from None
    except asyncio.LimitOverrunError:
        raise AgentProtocolError("agent message exceeds 64 KiB") from None
    if len(line) > MAX_MESSAGE_BYTES:
        raise AgentProtocolError("agent message exceeds 64 KiB")
    try:
        value = json.loads(line.decode("utf-8"), object_pairs_hook=_strict_object, parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        raise AgentProtocolError("agent emitted invalid UTF-8 JSON") from None
    if not isinstance(value, dict):
        raise AgentProtocolError("agent message must be a JSON object")
    return value
