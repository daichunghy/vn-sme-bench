"""Connect the JSON Lines runner to an existing agent's HTTPS turn endpoint."""

from __future__ import annotations

import json
import os
import sys
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4

from ..stdio import MAX_MESSAGE_BYTES
from .pack import read_json


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _checked_url(value: str) -> str:
    parsed = urlsplit(value)
    loopback = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    if (
        not parsed.hostname or parsed.username is not None or parsed.password is not None
        or parsed.fragment or (parsed.scheme != "https" and not (parsed.scheme == "http" and loopback))
    ):
        raise ValueError("agent endpoint must use HTTPS or loopback HTTP, without URL credentials")
    return value


def main() -> None:
    try:
        url = _checked_url(os.environ.get("VN_SME_AGENT_HTTP_URL", ""))
        token = os.environ.get("VN_SME_AGENT_HTTP_TOKEN")
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        opener = build_opener(_NoRedirect())
        session_id = str(uuid4())
        for line in sys.stdin.buffer:
            event = read_json(line.decode("utf-8"))
            data = json.dumps({"session_id": session_id, "event": event}, ensure_ascii=False).encode("utf-8")
            with opener.open(Request(url, data=data, headers=headers), timeout=30) as response:
                raw = response.read(MAX_MESSAGE_BYTES)
                if len(raw) == MAX_MESSAGE_BYTES:
                    raise ValueError("agent response is too large")
            message = read_json(raw.decode("utf-8"))
            if not isinstance(message, dict):
                raise ValueError("agent response must be a JSON object")
            data = json.dumps(message, ensure_ascii=False, allow_nan=False).encode("utf-8") + b"\n"
            if len(data) > MAX_MESSAGE_BYTES:
                raise ValueError("agent response is too large")
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()
            if message.get("type") == "finish":
                return
        raise ValueError("incomplete agent exchange")
    except (OSError, URLError, ValueError, RecursionError):
        print("HTTP agent exchange failed", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
