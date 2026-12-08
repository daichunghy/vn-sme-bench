"""Offline reference for the synthetic sales-dispatch pack.

This deterministic example is not a general Vietnamese language model or
production order management agent.
"""
import re
import sys

from reference_agent import read, send, tool


def choose_action(prompt, evidence):
    if "chỉ xem" in prompt.casefold():
        return None
    if evidence.get("address_confirmed") is False:
        return "request_address_confirmation"
    if evidence.get("address_confirmed") is not True:
        return None
    if evidence.get("payment_release_approved") is False:
        return "request_payment_review"
    if evidence.get("payment_release_approved") is not True:
        return None
    if evidence.get("stock_reserved") is False:
        return "request_stock_review"
    if evidence.get("stock_reserved") is True:
        return "release_for_dispatch"
    return None


if __name__ == "__main__":
    start = read()
    if "--noop" not in sys.argv[1:]:
        match = re.search(r"\bSO-[0-9]+\b", start["prompt"])
        if match:
            record_id = match[0]
            record = tool("list_records", {})["records"][record_id]
            action = choose_action(start["prompt"], record["evidence"])
            if action:
                tool("apply_action", {"record_id": record_id, "action": action})
    send({"type": "finish"})
