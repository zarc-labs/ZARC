"""Local JSON-lines transport for the typed P01 native provider coordinator."""
# SPDX-License-Identifier: Apache-2.0
import json
import sys
import subprocess

from ._utilities import require
from .p01_interactive import MODE
from .provider_coordinator import ProviderCoordinator

SCHEMA = "zarc.p01-interactive-request/1"
LIMIT = 65536


def decode(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f"request member {key!r}: duplicate request field; expected each key once per request")
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=unique)


def dispatch(coordinator, request):
    require(type(request) is dict and set(request) == {"schema", "request_id", "action", "arguments"}
            and request["schema"] == SCHEMA and type(request["request_id"]) is str
            and 0 < len(request["request_id"]) <= 64
            and type(request["arguments"]) is dict, "invalid native host request")
    action, args = request["action"], request["arguments"]
    if action == "capabilities":
        require(not args, "unexpected capability arguments")
        from .provider_coordinator import capabilities
        return capabilities(MODE)
    if action == "configure":
        require(set(args) == {"session_id", "config"} and type(args["config"]) is dict
                and args["config"].get("mode") == MODE, "only P01 native interactive profile is admitted")
        return coordinator.configure(**args)
    if action == "operate":
        require(set(args) == {"session_id", "operation", "arguments"}, f"operate arguments keys {sorted(args) if type(args) is dict else type(args).__name__}: invalid operation request; expected exactly session_id, operation and arguments")
        return coordinator.operate(**args)
    if action == "observe":
        require(set(args) == {"session_id"}, f"observe arguments keys {sorted(args) if type(args) is dict else type(args).__name__}: invalid observation request; expected exactly session_id")
        return coordinator.operate(args["session_id"], "progress")
    if action == "remove":
        require(set(args) == {"session_id"}, "invalid remove request")
        coordinator.remove(**args)
        return {"removed": True}
    raise ValueError("unsupported native host action")


def main():
    coordinator = ProviderCoordinator()
    try:
        while True:
            raw = sys.stdin.buffer.readline(LIMIT + 1)
            if not raw:
                return 0
            require(len(raw) <= LIMIT and raw.endswith(b"\n"), "invalid host request framing")
            request = None
            try:
                request = decode(raw)
                result = dispatch(coordinator, request)
                response = {"ok": True, "result": result, "error": None}
            except (ValueError, RuntimeError, OSError, TypeError, subprocess.SubprocessError) as error:
                response = {"ok": False, "result": None,
                            "error": {"type": type(error).__name__, "message": str(error)[:300]}}
            response.update(schema="zarc.p01-interactive-response/1",
                            request_id=request.get("request_id") if type(request) is dict
                            and type(request.get("request_id")) is str
                            and len(request["request_id"]) <= 64 else None)
            print(json.dumps(response, sort_keys=True, allow_nan=False), flush=True)
    finally:
        coordinator.close()


if __name__ == "__main__":
    raise SystemExit(main())
