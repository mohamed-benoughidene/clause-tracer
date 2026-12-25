"""A stand-in engine for the shell tests: reads requests, writes replies, events and asks."""

import json
import os
import sys


def _write(message: dict[str, object]) -> None:
    message["protocol_version"] = "1.0.0"
    sys.stdout.write(json.dumps(message) + "\n")
    sys.stdout.flush()


def _response(request_id: str, result: dict[str, object]) -> None:
    _write({"type": "response", "id": request_id, "result": result})


def _read_answer(answered: dict[str, dict[str, object]]) -> bool:
    """Read lines until one ask is answered. False at the end of the input."""
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return False
        message = json.loads(line)
        if message.get("type") == "answer":
            answered[str(message["id"])] = message.get("result", {})
            return True


def main() -> int:
    answered: dict[str, dict[str, object]] = {}
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return 0
        message = json.loads(line)
        if message.get("type") == "answer":
            answered[str(message["id"])] = message.get("result", {})
            continue
        request_id = str(message["id"])
        method = message["method"]
        params = message.get("params", {})
        if method == "hello":
            if os.environ.get("FAKE_HELLO_FAILS") == "1":
                # Like an engine whose password store is locked: it refuses, then it ends.
                error = {"code": "secret_store_unavailable", "context": {"reason": "locked"}}
                _write({"type": "error", "id": request_id, "error": error})
                return 5
            if os.environ.get("FAKE_HELLO_ASKS") == "1":
                # Like an engine with no system key store: it asks before it answers hello.
                _write({"type": "ask", "id": "h1", "ask": "new_passphrase", "body": {}})
                while "h1" not in answered:
                    if not _read_answer(answered):
                        return 0
            _response(
                request_id,
                {"protocol_version": "1.0.0", "app_version": "t", "store": "ready"},
            )
        elif method == "list_reviews":
            _response(request_id, {"reviews": []})
        elif method == "get_settings":
            _response(request_id, {"settings": {"theme": "system", "text_size": 100}})
        elif method == "ping_event":
            _write({"type": "event", "event": "ping", "data": {"id": request_id}})
            _response(request_id, {})
        elif method == "ping_events":
            for number in range(int(params["count"])):
                _write({"type": "event", "event": "ping", "data": {"n": number}})
            _response(request_id, {})
        elif method == "ask_me":
            _write({"type": "ask", "id": "a1", "ask": "passphrase", "body": {}})
            while "a1" not in answered:
                if not _read_answer(answered):
                    return 0
            _response(request_id, {"echo": answered.pop("a1")})
        elif method == "die":
            os._exit(3)
        else:
            _write(
                {
                    "type": "error",
                    "id": request_id,
                    "error": {"code": -32601, "context": {"method": method}},
                }
            )


if __name__ == "__main__":
    raise SystemExit(main())
