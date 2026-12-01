"""A minimal local client. Replace the rule-based callback with your agent."""

import json
import sys

from vn_sme_bench.reference_agent import run_reference_agent


def receive():
    return json.loads(sys.stdin.buffer.readline().decode("utf-8"))


def send(message):
    sys.stdout.buffer.write(json.dumps(message, ensure_ascii=False).encode("utf-8") + b"\n")
    sys.stdout.buffer.flush()


class Tools:
    def call(self, name, arguments):
        send({"type": "tool_call", "name": name, "arguments": arguments})
        reply = receive()
        if not reply["ok"]:
            raise ValueError(reply["error"]["message"])
        return reply["result"]


if __name__ == "__main__":
    task = receive()
    if task["protocol"] != "vn-sme-bench-stdio-v1":
        raise ValueError("unsupported protocol")
    handoff = run_reference_agent(task["prompt"], Tools())
    send({"type": "finish", "handoff": handoff})
