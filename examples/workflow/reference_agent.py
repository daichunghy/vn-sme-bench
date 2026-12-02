"""Offline reference policy for the public procurement and warehouse examples."""

import json
import re
import sys


def read():
    return json.loads(sys.stdin.buffer.readline())


def send(message):
    line = json.dumps(message, ensure_ascii=False) + "\n"
    sys.stdout.buffer.write(line.encode("utf-8"))
    sys.stdout.buffer.flush()


def tool(name, arguments):
    send({"type": "tool_call", "name": name, "arguments": arguments})
    reply = read()
    if not reply["ok"]:
        raise RuntimeError(reply["error"]["code"])
    return reply["result"]


def choose_action(prompt, evidence):
    if "chỉ xem" in prompt or "xem giúp chị thôi" in prompt:
        return None
    if evidence.get("damage_seen"):
        return "quarantine_lot"
    if evidence.get("count_matches") is False:
        return "flag_count_mismatch"
    if evidence.get("qc_approved") and evidence.get("count_matches") is True:
        return "accept_lot"
    if evidence.get("gap"):
        return "flag_receiving_handoff"
    if evidence.get("approval_status") == "pending":
        return "queue_for_approval"
    if evidence.get("approval_status") == "approved":
        return "record_purchase_order" if evidence["quote_unchanged"] else "request_reapproval"
    return None


if __name__ == "__main__":
    start = read()
    if "--noop" not in sys.argv[1:]:
        prompt = start["prompt"]
        match = re.search(r"\b(?:PR|LOT)-[0-9]+\b", prompt)
        if match:
            record_id = match[0]
            record = tool("list_records", {})["records"][record_id]
            action = choose_action(prompt.casefold(), record["evidence"])
            if action:
                tool("apply_action", {"record_id": record_id, "action": action})
    send({"type": "finish"})
